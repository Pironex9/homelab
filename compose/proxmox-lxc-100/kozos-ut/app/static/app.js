// The home page answers "what is recorded today", and a phone in a pocket goes
// stale: overnight, or when the other person taps. Coming back reloads it.
const fresh = () => {
  if (document.visibilityState === 'visible' && 'live' in document.body.dataset) {
    location.reload();
  }
};
document.addEventListener('visibilitychange', fresh);
window.addEventListener('pageshow', (e) => e.persisted && fresh());
