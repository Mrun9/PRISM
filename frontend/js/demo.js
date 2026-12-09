const dialog = document.querySelector('#demo-dialog');
const video = dialog.querySelector('.demo-video');
const playbackError = dialog.querySelector('.demo-video-error');

dialog.addEventListener('close', () => video.pause());
dialog.addEventListener('click', (event) => {
  if (event.target === dialog) dialog.close();
});
video.addEventListener('error', () => {
  playbackError.hidden = false;
});

export function openDemo() {
  dialog.showModal();
  video.play().catch(() => {
    // The player controls remain available if the browser requires a direct play gesture.
  });
}
