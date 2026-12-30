// The home page answers "what is recorded today", and a phone in a pocket goes
// stale: overnight, or when the other person taps. Coming back reloads it.
const fresh = () => {
  if (document.visibilityState === 'visible' && 'live' in document.body.dataset) {
    location.reload();
  }
};
document.addEventListener('visibilitychange', fresh);
window.addEventListener('pageshow', (e) => e.persisted && fresh());

// Ask before a form that cannot be undone from the page.
document.addEventListener('submit', (e) => {
  const text = e.target.dataset.confirm;
  if (text && !confirm(text)) e.preventDefault();
});

// Preview of the completed odometer reading. The server works it out again.
const odometer = document.querySelector('[data-readings]');
if (odometer) {
  const readings = JSON.parse(odometer.dataset.readings);
  const date = document.querySelector('#date');
  const out = document.querySelector('output[for~=odometer]');
  const show = () => {
    const digits = odometer.value.replaceAll(' ', '');
    const before = readings.filter(([day]) => day <= date.value).map(([, km]) => km);
    const previous = Math.max(...before);
    let km = Number(digits);
    if (digits.length === 3) {
      km += Math.floor(previous / 1000) * 1000;
      if (km <= previous) km += 1000;
    }
    out.textContent = before.length && /^[0-9]{3,7}$/.test(digits) && km > previous
      ? `${km.toLocaleString('hu')} km, az előző óta ${(km - previous).toLocaleString('hu')} km. ` : '';
  };
  odometer.addEventListener('input', show);
  date.addEventListener('input', show);
  show();
}
