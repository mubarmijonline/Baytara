// The light inside a glowing card sits under the pointer. Written straight to the element: a
// render for every pixel the mouse moves would be felt. A finger has no hover, so it is ignored.
export function followLight(event) {
  if (event.pointerType === 'touch') return;
  const box = event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty('--x', `${event.clientX - box.left}px`);
  event.currentTarget.style.setProperty('--y', `${event.clientY - box.top}px`);
}
