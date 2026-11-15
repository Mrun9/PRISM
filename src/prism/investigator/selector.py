"""Assumption-specific passage selection, content caching, and budget enforcement."""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Sequence
from threading import RLock

from prism.contracts.assumption import Assumption
from prism.contracts.budget import RunBudget, default_estimate_tokens
from prism.contracts.passage import (
    ContentCache,
    EvidenceRelationship,
    RelevanceCache,
    SelectedPassage,
    create_passage_id,
)
from prism.contracts.product import ProductIdea

logger = logging.getLogger(__name__)

SELECTION_POLICY_VERSION = "2026.1"

# Terms indicating unrelated transactional, booking, or e-commerce workflows
UNRELATED_TRANSACTIONAL_TERMS = {
    "booking",
    "book now",
    "reservation",
    "reservations",
    "credit card",
    "checkout",
    "check-in time",
    "price per night",
    "room rate",
    "room rates",
    "cancellation policy",
    "non-refundable",
    "add to cart",
    "shopping cart",
    "pay now",
    "discount code",
    "best rates",
    "promo code",
}

# General hardware, distributed systems, and behavioral failure / friction mechanism keywords
DEFAULT_MECHANISM_CUES = {
    "offline",
    "bluetooth",
    "ble",
    "provisioning",
    "battery",
    "drain",
    "drained",
    "depletion",
    "depleted",
    "fail",
    "failure",
    "failing",
    "jam",
    "jammed",
    "obstruction",
    "timeout",
    "latency",
    "stale",
    "cache",
    "caching",
    "disconnected",
    "unreachable",
    "credential",
    "expired",
    "sync",
    "synchronization",
    "mesh",
    "firmware",
    "power outage",
    "false alarm",
    "abandoned",
    "manual override",
    "lockout",
    "locked out",
    "glitch",
    "overheat",
    "overheating",
    "wear",
    "breakdown",
    "corrupt",
    "corruption",
    "unresponsive",
    "retry",
    "collision",
}


class PassageSelector:
    """Ranks and extracts assumption-specific passages under strict token budgets."""

    def __init__(
        self,
        policy_version: str = SELECTION_POLICY_VERSION,
        relevance_threshold: float = 0.35,
        content_cache: ContentCache | None = None,
        relevance_cache: RelevanceCache | None = None,
    ) -> None:
        self.policy_version = policy_version
        self.relevance_threshold = relevance_threshold
        self.content_cache = content_cache or ContentCache()
        self.relevance_cache = relevance_cache or RelevanceCache()
        self.evaluated_passages: list[SelectedPassage] = []
        self._lock = RLock()

    def rank_candidate_search_results(
        self,
        candidates: Sequence[tuple[str, str]],
        assumption: Assumption,
        product: ProductIdea,
        limit: int = 6,
    ) -> list[tuple[str, str]]:
        """Rank titles/snippets before fetching pages: search broadly, fetch narrowly."""
        assumption_terms = set(re.findall(r"\w{3,}", assumption.statement.lower()))
        product_terms = set(re.findall(r"\w{3,}", product.name.lower()))
        for f in product.features:
            product_terms.update(re.findall(r"\w{3,}", f.name.lower()))

        scored_candidates: list[tuple[float, tuple[str, str]]] = []
        for url, title in candidates:
            lower_title = title.lower()
            lower_url = url.lower()
            combined = f"{lower_title} {lower_url}"

            # Filter out obvious transactional booking/e-commerce URLs
            if any(term in combined for term in UNRELATED_TRANSACTIONAL_TERMS) and not any(
                term in (assumption.statement + " " + product.description).lower()
                for term in UNRELATED_TRANSACTIONAL_TERMS
            ):
                continue

            words = set(re.findall(r"\w+", combined))
            match_assumption = len(words.intersection(assumption_terms)) * 2.0
            match_product = len(words.intersection(product_terms)) * 1.5
            match_mechanism = len(words.intersection(DEFAULT_MECHANISM_CUES)) * 2.5
            score = match_assumption + match_product + match_mechanism
            scored_candidates.append((score, (url, title)))

        scored_candidates.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored_candidates[:limit]]

    def extract_candidate_passages(
        self,
        text: str,
        url: str,
        title: str,
        content_hash: str,
    ) -> list[tuple[str, str]]:
        """Extract clean, discrete paragraph passages with unique hashes from page text."""
        # Split by empty lines or newline breaks
        raw_paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if not raw_paragraphs:
            raw_paragraphs = [line.strip() for line in text.splitlines() if line.strip()]

        passages: list[tuple[str, str]] = []
        for p in raw_paragraphs:
            # Normalize whitespace
            clean = " ".join(p.split())
            # Skip tiny headers or navigation fragments (< 80 chars)
            if len(clean) < 80:
                continue
            # Chunk large text blocks (> 1600 chars) into manageable excerpts
            if len(clean) > 1600:
                sub_parts = [clean[i : i + 1400] for i in range(0, len(clean), 1200)]
                for sub in sub_parts:
                    p_hash = hashlib.sha256(sub.encode("utf-8")).hexdigest()[:16]
                    passages.append((sub, p_hash))
            else:
                p_hash = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]
                passages.append((clean, p_hash))

        return passages

    def score_passage(
        self,
        text: str,
        assumption: Assumption,
        product: ProductIdea,
    ) -> tuple[float, EvidenceRelationship, str | None, str | None]:
        """Score a passage against an assumption, classify relationship, and capture rejection reasons."""
        lower_text = text.lower()

        # Check for transactional/booking noise
        transactional_matches = [
            term for term in UNRELATED_TRANSACTIONAL_TERMS if term in lower_text
        ]
        if not any(
            term in (assumption.statement + " " + product.description).lower()
            for term in UNRELATED_TRANSACTIONAL_TERMS
        ) and (
            len(transactional_matches) >= 2
            or any(
                t in lower_text
                for t in (
                    "book now",
                    "credit card",
                    "price per night",
                    "room rate",
                    "shopping cart",
                    "pay now",
                )
            )
        ):
            return (
                0.1,
                EvidenceRelationship.IRRELEVANT,
                None,
                "unrelated_transactional_or_booking_content",
            )

        words = set(re.findall(r"\w+", lower_text))
        assumption_terms = set(re.findall(r"\w{3,}", assumption.statement.lower()))
        product_terms = set(re.findall(r"\w{3,}", product.name.lower()))
        for feat in product.features:
            product_terms.update(re.findall(r"\w{3,}", feat.name.lower()))

        matched_mechanisms = sorted(
            {
                cue
                for cue in DEFAULT_MECHANISM_CUES
                if cue in lower_text or any(w.startswith(cue) or cue == w for w in words)
            }
        )
        matched_assumption = words.intersection(assumption_terms)
        matched_product = words.intersection(product_terms)

        overlap_assumption = len(matched_assumption) / max(1, len(assumption_terms))
        overlap_product = len(matched_product) / max(1, min(len(product_terms), 4))
        has_mechanism = min(1.0, len(matched_mechanisms) * 0.4)

        score_components = 0.45 * overlap_assumption + 0.25 * overlap_product + 0.30 * has_mechanism
        relevance = round(min(0.98, max(0.05, score_components)), 2)

        if relevance < self.relevance_threshold:
            return relevance, EvidenceRelationship.IRRELEVANT, None, "below_relevance_threshold"

        mechanism_str = ", ".join(matched_mechanisms[:4]) if matched_mechanisms else None

        # Classify relationship:
        # DIRECT: addresses the specific assumption, product context, and mechanisms
        if (
            (matched_product or overlap_assumption >= 0.35)
            and matched_assumption
            and matched_mechanisms
        ):
            relationship = EvidenceRelationship.DIRECT
        # ANALOGOUS: describes a comparable failure mechanism without product-specific naming
        elif matched_mechanisms and (matched_assumption or len(matched_mechanisms) >= 2):
            relationship = EvidenceRelationship.ANALOGOUS
        # BACKGROUND: general domain/protocol terminology
        elif matched_assumption or matched_product:
            relationship = EvidenceRelationship.BACKGROUND
        else:
            relationship = EvidenceRelationship.IRRELEVANT
            return relevance, relationship, mechanism_str, "below_relevance_threshold"

        return relevance, relationship, mechanism_str, None

    def select_passages_for_assumption(
        self,
        assumption: Assumption,
        product: ProductIdea,
        raw_pages: Sequence[tuple[str, str, str, str]],  # (url, title, text, content_hash)
        budget: RunBudget | None = None,
    ) -> tuple[list[SelectedPassage], list[SelectedPassage]]:
        """Extract, score, cache, deduplicate, and token-bound passages for a single assumption.

        Returns:
            (selected_passages, rejected_passages)
        """
        all_candidates: list[SelectedPassage] = []
        seen_exact_hashes: set[str] = set()
        seen_domains_and_mechanisms: set[tuple[str, str]] = set()

        for url, title, text, content_hash in raw_pages:
            self.content_cache.set(url, content_hash, text)
            passages = self.extract_candidate_passages(text, url, title, content_hash)

            for p_text, p_hash in passages:
                # Check relevance cache
                cached = self.relevance_cache.get(
                    assumption.model_dump_json() + product.model_dump_json() + url + content_hash,
                    p_hash,
                    self.policy_version,
                )
                if cached is not None:
                    passage = cached
                else:
                    rel_score, rel_type, mech, rej = self.score_passage(p_text, assumption, product)
                    token_count = (
                        budget.estimate_tokens(p_text)
                        if budget
                        else default_estimate_tokens(p_text)
                    )
                    passage = SelectedPassage(
                        passage_id=create_passage_id(url, p_text),
                        source_url=url,
                        title=title,
                        exact_text=p_text,
                        content_hash=content_hash,
                        relevance_score=rel_score,
                        evidence_relationship=rel_type,
                        rejection_reason=rej,
                        matched_mechanism=mech,
                        token_count=token_count,
                    )
                    self.relevance_cache.set(
                        assumption.model_dump_json()
                        + product.model_dump_json()
                        + url
                        + content_hash,
                        p_hash,
                        self.policy_version,
                        passage,
                    )

                all_candidates.append(passage)

        # Deduplicate and filter candidates
        retained: list[SelectedPassage] = []
        rejected: list[SelectedPassage] = []

        # Sort candidates by relevance descending, prioritizing Direct over Analogous
        relationship_weights = {
            EvidenceRelationship.DIRECT: 3,
            EvidenceRelationship.ANALOGOUS: 2,
            EvidenceRelationship.BACKGROUND: 1,
            EvidenceRelationship.IRRELEVANT: 0,
        }
        all_candidates.sort(
            key=lambda p: (relationship_weights[p.evidence_relationship], p.relevance_score),
            reverse=True,
        )

        max_passages = budget.limits.max_passages_sent_per_assumption if budget else 3
        max_tokens = budget.limits.max_evidence_tokens_per_call if budget else 1200
        current_tokens = 0

        for candidate in all_candidates:
            if candidate.evidence_relationship == EvidenceRelationship.IRRELEVANT:
                rejected.append(candidate)
                continue

            # Check duplicate text hash
            p_hash = hashlib.sha256(candidate.exact_text.encode("utf-8")).hexdigest()[:16]
            if p_hash in seen_exact_hashes:
                rej_p = candidate.model_copy(update={"rejection_reason": "duplicate_exact_excerpt"})
                rejected.append(rej_p)
                continue

            # Check syndicated copy on same domain with identical mechanism
            domain_mech = (candidate.source_domain, candidate.matched_mechanism or "")
            if domain_mech in seen_domains_and_mechanisms and candidate.matched_mechanism:
                rej_p = candidate.model_copy(
                    update={"rejection_reason": "duplicate_syndicated_mechanism"}
                )
                rejected.append(rej_p)
                continue

            # Enforce max passages count
            if len(retained) >= max_passages:
                rej_p = candidate.model_copy(
                    update={"rejection_reason": "max_passages_per_assumption_exceeded"}
                )
                rejected.append(rej_p)
                continue

            if budget and not budget.can_add_evidence_tokens(
                current_tokens + candidate.token_count
            ):
                rejected.append(
                    candidate.model_copy(
                        update={"rejection_reason": "cumulative_evidence_budget_exhausted"}
                    )
                )
                continue

            # Enforce token context budget
            if current_tokens + candidate.token_count > max_tokens:
                rej_p = candidate.model_copy(
                    update={"rejection_reason": "exceeds_context_token_budget"}
                )
                rejected.append(rej_p)
                continue

            # Passed all filters
            seen_exact_hashes.add(p_hash)
            if candidate.matched_mechanism:
                seen_domains_and_mechanisms.add(domain_mech)
            current_tokens += candidate.token_count
            retained.append(candidate)

        with self._lock:
            self.evaluated_passages.extend(retained)
            self.evaluated_passages.extend(rejected)

        return retained, rejected
