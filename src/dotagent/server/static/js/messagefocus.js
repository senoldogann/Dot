// Where a held message stands with its reactions over it and its menu under it (item 2449), as DotNext's
// `focusPlacement`. Pure, so that it runs under Node without a page.

/**
 * Where the held message's group stands: its reactions (`bar` tall), the message (`height` tall, its top at `top` on the
 * screen) and its menu (`menu` tall), `gap` apart, between `viewTop` and `viewBottom`. The group keeps the message where
 * it was when it fits there; else it moves up or down as little as it can, and a message taller than the room left is
 * shown to that height from its start.
 * @param {{ top: number, height: number, bar: number, menu: number, gap: number, viewTop: number, viewBottom: number }} place
 * @returns {{ top: number, messageHeight: number }} the group's top and the height the message is shown at
 */
export function focusPlacement({ top, height, bar, menu, gap, viewTop, viewBottom }) {
  const barPart = bar > 0 ? bar + gap : 0;
  const menuPart = menu > 0 ? menu + gap : 0;
  const room = Math.max(0, viewBottom - viewTop - barPart - menuPart);
  const messageHeight = Math.min(height, room);
  const whole = barPart + messageHeight + menuPart;
  const wanted = top - barPart;
  const lowest = viewBottom - whole;
  return { top: Math.max(viewTop, Math.min(wanted, lowest)), messageHeight };
}
