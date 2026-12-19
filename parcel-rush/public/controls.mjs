export function keyAction(key, { id, paused = false, lanes = [] } = {}) {
  const k = key.toLowerCase();
  if (k === 'm') return { type: 'mute' };
  if (k === 'p' || k === 'escape') return { type: paused ? 'resume' : 'pause' };
  if (id == null || paused) return null;
  if (k === ' ') return { type: 'scan', id };
  if (/^[1-8]$/.test(k) && lanes.includes(Number(k))) return { type: 'sort', id, lane: Number(k) };
  return null;
}

export function parcelRoute(parcel, names) {
  const { damaged, returned, unreadable, express, fragile, handled, region, scanned } = parcel;
  if (!scanned) return null;
  const lane = damaged ? 7 : returned ? 6 : unreadable ? 8 : express ? 5 : region;
  const handling = handled ? null : damaged ? 'File damage report' : unreadable ? 'Inspect label' : fragile ? 'Secure fragile parcel' : null;
  return { lane, name: names[lane - 1], handling };
}

export function coachStep(shift, parcel, route) {
  if (shift?.mode !== 'tutorial' || shift.state !== 'playing' || !parcel) return null;
  if (parcel.scanning) return { action: 'wait', title: 'Reading the barcode…', text: 'The scanner will tell you where the parcel goes.' };
  if (!route) return { action: 'scan', title: 'Scan this parcel', text: 'The box is already selected. Scan it to see where it goes.', button: 'Scan parcel', key: 'Space' };
  if (route.handling) return { action: 'handle', title: 'The barcode won’t scan', text: 'Inspect the label by hand. Unreadable labels go to Inspection.', button: 'Inspect label' };
  return { action: 'sort', title: `Send it to ${route.name}`, text: `Tap the glowing bin, drag the box into it, or press ${route.lane}.`, lane: route.lane };
}
