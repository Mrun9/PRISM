"""Local PRISM website and API adapter. Run with ``python -m prism.web``.

The research pipeline, source verification and benchmark calculations remain owned by
existing PRISM modules. This server is for a single user's local checkout, not public hosting.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from prism.contracts.budget import BudgetLimits, RunBudget
from prism.contracts.product import ProductIdea
from prism.contracts.report import StressTestReport
from prism.memory.evidence_store import EvidenceStore
from prism.providers import BaseLLMProvider, MockLLMProvider, NavigatorProvider
from prism.providers.navigator import _load_env_fallback
from prism.tools.evidence_pool_search import EvidencePoolSearchTool
from prism.tools.mock_search import MockSearchTool
from prism.tools.web_search import WebSearchTool

ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger(__name__)


def now() -> str:
    return datetime.now(UTC).isoformat()


class AnalysisRequest(BaseModel):
    example_id: str | None = Field(default=None, max_length=100)
    product: ProductIdea | None = None
    provider: Literal["navigator", "mock"] = "navigator"
    web_search: Literal["off", "serper", "brave", "duckduckgo"] = "off"

    @model_validator(mode="after")
    def validate_input(self) -> AnalysisRequest:
        if (self.product is None) == (self.example_id is None):
            raise ValueError("Supply either a product or an example_id")
        if self.provider == "mock" and self.web_search != "off":
            raise ValueError("Offline smoke tests cannot use live web search")
        return self


class Workspace:
    def __init__(self, root: Path = ROOT, data_dir: Path | None = None) -> None:
        self.root = root
        self.data_dir = data_dir or root / "data" / "workspace"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.pool_path = Path(os.getenv("PRISM_DB_PATH", str(root / "data/prism_evidence.db")))
        if not self.pool_path.is_absolute():
            self.pool_path = root / self.pool_path
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prism-analysis")
        self.jobs: dict[str, dict[str, Any]] = {}
        self.examples = json.loads((root / "resources/website_examples.json").read_text())
        for path in self.data_dir.glob("run_*.json"):
            try:
                job = json.loads(path.read_text())
                if job.get("status") in {"queued", "running"}:
                    job.update(
                        status="interrupted", detail="Server stopped before this run finished."
                    )
                self.jobs[job["id"]] = job
            except (ValueError, OSError, KeyError):
                logger.warning("Skipped an unreadable workspace run")

    def config(self) -> dict[str, Any]:
        providers = {
            p: bool(os.getenv(k))
            for p, k in (
                ("navigator", "UF_NAVIGATOR_API_KEY"),
                ("serper", "SERPER_API_KEY"),
                ("brave", "BRAVE_SEARCH_API_KEY"),
            )
        }
        return {
            "csrf_token": self.token,
            "providers": providers,
            "default_search": "serper"
            if providers["serper"]
            else ("brave" if providers["brave"] else "off"),
            "pool_available": self.pool_path.is_file(),
            "model": os.getenv("UF_NAVIGATOR_DEFAULT_MODEL", "meta-llama/Llama-3.3-70B-Instruct"),
            "local_only": True,
        }

    def artifacts(self) -> list[tuple[Path, dict[str, Any]]]:
        result = []
        directory = self.root / "benchmarks/results"
        for path in sorted(directory.glob("benchmark_scorecard_*.json"), reverse=True):
            try:
                payload = json.loads(path.read_text())
                if isinstance(payload.get("products_evaluated"), list):
                    result.append((path, payload))
            except (OSError, ValueError, AttributeError):
                continue
        return result

    def saved_example(self, product_id: str) -> dict[str, Any] | None:
        for path, payload in self.artifacts():
            for card in payload["products_evaluated"]:
                if card.get("product_id") != product_id:
                    continue
                trace = card.get("prism", {}).get("trace", {})
                try:
                    report = StressTestReport.model_validate(trace["audited_report"])
                except (KeyError, ValidationError):
                    continue
                return {
                    "id": product_id,
                    "kind": "saved",
                    "source": str(path.relative_to(self.root)),
                    "provider": payload.get("provider"),
                    "evaluation_mode": payload.get("evaluation_mode", "unspecified"),
                    "status": trace.get("status", "unspecified"),
                    "created_at": payload.get("timestamp"),
                    "report": report.model_dump(mode="json"),
                    "trace": trace,
                }
        return None

    def example_list(self) -> list[dict[str, Any]]:
        return [
            {
                **p,
                "concept_source": self.examples["sources"][p["id"]],
                "saved_available": self.saved_example(p["id"]) is not None,
            }
            for p in self.examples["products"]
        ]

    def benchmarks(self, artifact_id: str | None = None) -> dict[str, Any]:
        artifacts = self.artifacts()
        menu = [
            {
                "id": p.stem,
                "timestamp": d.get("timestamp"),
                "provider": d.get("provider"),
                "mode": d.get("evaluation_mode", "unspecified"),
                "products": [c.get("product_name") for c in d["products_evaluated"]],
            }
            for p, d in artifacts
        ]
        chosen = next(((p, d) for p, d in artifacts if p.stem == artifact_id), None)
        if artifact_id and chosen is None:
            raise KeyError("Benchmark not found")
        if not artifacts:
            return {"runs": [], "selected": None}
        path, data = chosen or artifacts[0]
        cards = []
        for card in data["products_evaluated"]:
            entry = {k: copy.deepcopy(v) for k, v in card.items() if k not in {"prism", "baseline"}}
            for track in ("prism", "baseline"):
                score = card.get(track, {})
                trace = score.get("trace", {})
                entry[track] = {k: v for k, v in score.items() if k != "trace"}
                entry[track]["conditions"] = {
                    "status": trace.get("status", "not recorded"),
                    "budget_usage": trace.get("budget_usage"),
                    "web_search_budget": trace.get("web_search_budget"),
                    "web_queries": len(trace.get("web_search_queries", [])),
                    "pool_queries": len(trace.get("pool_queries", [])),
                    "source_count": len(
                        trace.get("audited_report", {}).get("evidence_gathered", [])
                    ),
                    "recovery_issues": trace.get("recovery_issues", []),
                    "ground_truth_recall": trace.get("ground_truth_recall"),
                }
            cards.append(entry)
        return {
            "runs": menu,
            "selected": {
                "id": path.stem,
                "source": str(path.relative_to(self.root)),
                "timestamp": data.get("timestamp"),
                "provider": data.get("provider"),
                "evaluation_mode": data.get("evaluation_mode", "unspecified"),
                "analysis_status": data.get("analysis_status", "not recorded"),
                "metric_definitions": data.get("metric_definitions", {}),
                "products": cards,
            },
        }

    def pool(self, query: str = "", source_type: str = "") -> dict[str, Any]:
        if not self.pool_path.is_file():
            return {"available": False, "items": [], "sources": [], "total": 0}
        # Read-only access: viewing and searching never mutate the source pool.
        with sqlite3.connect(self.pool_path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            total = conn.execute("SELECT count(*) FROM evidence").fetchone()[0]
            verified = conn.execute("SELECT count(*) FROM evidence WHERE verified=1").fetchone()[0]
            groups = [
                dict(r)
                for r in conn.execute(
                    "SELECT source_type, domain, count(*) AS count FROM evidence "
                    "GROUP BY source_type, domain ORDER BY count DESC"
                )
            ]
            hosts: Counter[str] = Counter()
            for ref, count in conn.execute(
                "SELECT source_reference, count(*) FROM evidence GROUP BY source_reference"
            ):
                hosts[urlsplit(ref).hostname or "Dataset reference"] += count
            params: list[Any] = []
            if source_type:
                params.append(source_type)
            if query:
                terms = re.findall(r"[\w]+", query, flags=re.UNICODE)[:12]
                if terms:
                    match = " OR ".join('"' + term + '"' for term in terms)
                    sql = (
                        "SELECT e.* FROM evidence e JOIN evidence_fts f ON e.id=f.id "
                        "WHERE evidence_fts MATCH ?"
                        + (" AND e.source_type=?" if source_type else "")
                        + " ORDER BY bm25(evidence_fts) LIMIT 30"
                    )
                    rows = conn.execute(sql, [match, *params]).fetchall()
                else:
                    rows = []
            else:
                rows = []  # Do not expose an arbitrary pool sample as relevant evidence.
            return {
                "available": True,
                "reference": self.pool_path.name,
                "total": total,
                "verified": verified,
                "groups": groups,
                "sources": [{"host": host, "count": count} for host, count in hosts.most_common()],
                "items": [dict(r) for r in rows],
                "query": query,
                "note": "Pooled source records are analog leads. Dataset names are not persisted per row; source URLs, types and domains are shown as recorded.",
            }

    def snapshot_pool(self) -> EvidenceStore:
        store = EvidenceStore(":memory:")
        if self.pool_path.is_file():
            with sqlite3.connect(
                self.pool_path.resolve().as_uri() + "?mode=ro", uri=True
            ) as source:
                source.backup(store._conn)
        return store

    def _save(self, job: dict[str, Any]) -> None:
        path = self.data_dir / (job["id"] + ".json")
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(job, ensure_ascii=False))
        temporary.replace(path)

    def history(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                {k: v for k, v in job.items() if k not in {"result", "events"}}
                for job in sorted(self.jobs.values(), key=lambda j: j["created_at"], reverse=True)
            ]

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self.lock:
            return copy.deepcopy(self.jobs[job_id])

    def start(self, request: AnalysisRequest) -> dict[str, Any]:
        product = request.product
        if request.example_id:
            raw = next(
                (p for p in self.examples["products"] if p["id"] == request.example_id), None
            )
            if raw is None:
                raise ValueError("Unknown example")
            product = ProductIdea.model_validate(raw)
        assert product is not None
        config = self.config()
        if request.provider == "navigator" and not config["providers"]["navigator"]:
            raise ValueError("Configure UF_NAVIGATOR_API_KEY on the server to run the live agent.")
        if (
            request.web_search in {"serper", "brave"}
            and not config["providers"][request.web_search]
        ):
            raise ValueError(
                f"The {request.web_search} search provider is not configured on the server."
            )
        with self.lock:
            if any(j["status"] in {"queued", "running"} for j in self.jobs.values()):
                raise RuntimeError("An analysis is already running. Open History to follow it.")
            job: dict[str, Any] = {
                "id": "run_" + uuid4().hex,
                "product": product.model_dump(mode="json"),
                "provider": request.provider,
                "web_search": request.web_search,
                "status": "queued",
                "stage": "queued",
                "detail": "Waiting for the agent",
                "created_at": now(),
                "updated_at": now(),
                "events": [],
            }
            self.jobs[job["id"]] = job
            self._save(job)
            self.executor.submit(self._run, job["id"], request, product)
            return copy.deepcopy(job)

    def _run(self, job_id: str, request: AnalysisRequest, product: ProductIdea) -> None:
        from benchmarks.run_evals import run_prism_track

        def progress(stage: str, detail: str) -> None:
            with self.lock:
                job = self.jobs[job_id]
                job.update(status="running", stage=stage, detail=detail, updated_at=now())
                job["events"].append({"stage": stage, "detail": detail, "at": now()})
                self._save(job)

        store: EvidenceStore | None = None
        pool_store: EvidenceStore | None = None
        search: MockSearchTool | WebSearchTool | EvidencePoolSearchTool | None = None
        provider: BaseLLMProvider | None = None
        try:
            progress("preparing", "Opening an isolated evidence snapshot")
            store = self.snapshot_pool()
            provider = NavigatorProvider() if request.provider == "navigator" else MockLLMProvider()
            limits = BudgetLimits()
            budget = RunBudget(limits=limits)
            pool_tool = None
            if request.provider == "mock":
                search = MockSearchTool([])
            elif request.web_search != "off":
                search = WebSearchTool(
                    backend=request.web_search,
                    max_queries=limits.max_search_queries_per_product,
                    max_pages=limits.max_pages_fetched_per_product,
                )
                pool_store = store.snapshot()
                pool_tool = EvidencePoolSearchTool(pool_store)
            else:
                search = EvidencePoolSearchTool(store)
            score = run_prism_track(
                product,
                provider,
                store,
                search,
                verified_evidence_ids=store.verified_source_ids(),
                budget=budget,
                pool_tool=pool_tool,
                progress=progress,
            )
            trace = dict(score.trace)
            if isinstance(search, EvidencePoolSearchTool):
                trace["pool_queries"] = search.call_history
                trace["pool_sources"] = [e.model_dump(mode="json") for e in search.evidence_pool]
            report = StressTestReport.model_validate(trace["audited_report"])
            result = {
                "kind": "execution",
                "id": job_id,
                "provider": request.provider,
                "evaluation_mode": score.evaluation_mode,
                "status": trace.get("status", "complete"),
                "source": "data/workspace/" + job_id + ".json",
                "report": report.model_dump(mode="json"),
                "trace": trace,
                "conditions": {
                    "web_search": request.web_search,
                    "budget_limits": limits.model_dump(),
                },
            }
            with self.lock:
                job = self.jobs[job_id]
                job.update(
                    status="completed",
                    stage="completed",
                    updated_at=now(),
                    result=result,
                    detail="Analysis finished with limitations"
                    if trace.get("status") == "partial"
                    else "Analysis finished",
                )
                self._save(job)
        except Exception as exc:  # noqa: BLE001 - a worker must persist any failure
            logger.error("Analysis %s failed (%s)", job_id, type(exc).__name__)
            with self.lock:
                job = self.jobs[job_id]
                job.update(
                    status="failed",
                    stage="failed",
                    updated_at=now(),
                    detail=f"Analysis could not finish ({type(exc).__name__}). Check provider configuration and retry.",
                )
                self._save(job)
        finally:
            for resource in (search, pool_store, store, provider):
                if resource is not None and hasattr(resource, "close"):
                    resource.close()


class WorkspaceServer(ThreadingHTTPServer):
    workspace: Workspace


class Handler(BaseHTTPRequestHandler):
    server: WorkspaceServer
    server_version = "PRISM/1.0"

    @property
    def workspace(self) -> Workspace:
        return self.server.workspace

    def headers_for(
        self,
        status: int,
        content_type: str,
        length: int,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()

    def respond(self, value: Any, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False).encode()
        self.headers_for(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def valid_host(self) -> bool:
        client_ip = getattr(self, "client_address", ("", 0))[0]
        if client_ip in {"127.0.0.1", "::1", "::ffff:127.0.0.1"}:
            return True
        host = self.headers.get("Host", "")
        clean_host = host.split(":")[0].strip("[]").lower() if host else ""
        return (
            clean_host in {"127.0.0.1", "localhost", "0.0.0.0", "::1"}
            or clean_host.endswith(".local")
            or host in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
                "127.0.0.1",
                "localhost",
            }
        )

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self.valid_host():
            self.respond({"error": "Local access only"}, 403)
            return
        url = urlsplit(self.path)
        path = unquote(url.path)
        query = parse_qs(url.query)
        try:
            if path == "/api/config":
                self.respond(self.workspace.config())
            elif path == "/api/examples":
                self.respond(self.workspace.example_list())
            elif path.startswith("/api/examples/"):
                product_id = path.rsplit("/", 1)[-1]
                product = next(
                    (p for p in self.workspace.examples["products"] if p["id"] == product_id), None
                )
                if product is None:
                    raise KeyError(product_id)
                self.respond(
                    {"product": product, "analysis": self.workspace.saved_example(product_id)}
                )
            elif path == "/api/benchmarks":
                self.respond(self.workspace.benchmarks(query.get("run", [None])[0]))
            elif path == "/api/pool":
                self.respond(
                    self.workspace.pool(query.get("q", [""])[0][:200], query.get("type", [""])[0])
                )
            elif path == "/api/runs":
                self.respond(self.workspace.history())
            elif path.startswith("/api/runs/"):
                self.respond(self.workspace.get_job(path.rsplit("/", 1)[-1]))
            elif path.startswith("/api/"):
                self.respond({"error": "Endpoint not found"}, 404)
            else:
                self.serve_static(path)
        except KeyError:
            self.respond({"error": "Requested item was not found"}, 404)
        except (OSError, ValueError, sqlite3.Error):
            self.respond(
                {"error": "The local data could not be read. Check the server configuration."}, 500
            )

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if (
            not self.valid_host()
            or self.headers.get("X-PRISM-Token") != self.workspace.token
            or (origin and origin != "http://" + self.headers.get("Host", ""))
        ):
            self.respond({"error": "Request must come from this workspace"}, 403)
            return
        if self.path != "/api/runs":
            self.respond({"error": "Endpoint not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                self.respond({"error": "Product specification must be under 64 KB"}, 413)
                return
            request = AnalysisRequest.model_validate_json(self.rfile.read(length))
            self.respond(self.workspace.start(request), 202)
        except ValidationError:
            self.respond(
                {"error": "Provide a valid product, execution mode and search provider."}, 400
            )
        except ValueError as exc:
            self.respond({"error": str(exc)}, 400)
        except RuntimeError as exc:
            self.respond({"error": str(exc)}, 409)

    def serve_static(self, path: str) -> None:
        frontend = self.workspace.root / "frontend"
        clean = path.split("?")[0].rstrip("/") or "/"
        routes = {
            "/",
            "/index.html",
            "/about",
            "/examples",
            "/workspace",
            "/benchmarks",
            "/history",
            "/report.html",
        }
        if clean in routes or clean.startswith(("/examples/", "/workspace/")):
            target = frontend / "index.html"
        elif path in {"/styles.css", "/favicon.svg"} or path.startswith(("/js/", "/assets/")):
            target = (frontend / path.lstrip("/")).resolve()
            if not target.is_relative_to(frontend.resolve()):
                self.respond({"error": "Not found"}, 404)
                return
        elif "." not in Path(clean).name:
            target = frontend / "index.html"
        else:
            self.respond({"error": "Not found"}, 404)
            return
        if not target.is_file():
            self.respond({"error": "Not found"}, 404)
            return
        mime = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if mime.startswith("video/"):
            self.serve_video(target, mime)
            return
        body = target.read_bytes()
        if mime.startswith(("text/", "application/json", "application/javascript", "image/svg")):
            mime += "; charset=utf-8"
        self.headers_for(
            200,
            mime,
            len(body),
        )
        self.wfile.write(body)

    def serve_video(self, target: Path, mime: str) -> None:
        with target.open("rb") as video:
            size = os.fstat(video.fileno()).st_size
            start, end = 0, size - 1
            status = 200
            headers = {"Accept-Ranges": "bytes"}
            requested = re.fullmatch(
                r"bytes=([0-9]{0,19})-([0-9]{0,19})", self.headers.get("Range", "")
            )
            if requested and any(requested.groups()) and self.command == "GET":
                first, last = requested.groups()
                if first:
                    start = int(first)
                    end = min(end, int(last)) if last else end
                else:
                    start = max(0, size - int(last))
                if start > end:
                    headers["Content-Range"] = f"bytes */{size}"
                    self.headers_for(416, mime, 0, headers)
                    return
                status = 206
                headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            remaining = end - start + 1
            self.headers_for(status, mime, remaining, headers)
            if self.command == "HEAD":
                return
            video.seek(start)
            try:
                while remaining:
                    chunk = video.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except ConnectionError:
                # Browsers can cancel an in-flight read when the viewer seeks.
                return

    def log_message(self, fmt: str, *args: Any) -> None:
        logger.debug(fmt, *args)


def make_server(workspace: Workspace, port: int = 8000) -> WorkspaceServer:
    server = WorkspaceServer(("127.0.0.1", port), Handler)
    server.workspace = workspace
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    _load_env_fallback()
    logging.basicConfig(level=logging.WARNING)
    workspace = Workspace()
    server = make_server(workspace, args.port)
    print(f"PRISM local workspace: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        workspace.executor.shutdown(wait=False)


if __name__ == "__main__":
    main()
