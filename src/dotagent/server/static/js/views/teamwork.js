// A team's work, page by page (item 2289, #/teams/<id>/orders|objectives|handoffs): its agents' work orders, the
// objectives they serve and today's hand-offs, together, as a group chat's profile lists them on the phone. The team is
// read on each load, so an agent put in or taken out on its page is followed.

import { api } from "../api.js";
import { mountWork } from "./agentwork.js";

export function mount(root, ctx) {
  const teamId = ctx.params[0];
  return mountWork(root, ctx.params[1], `#/teams/${teamId}`, async () => {
    const detail = await api.get(`/teams/${teamId}`);
    return { team: detail.members.map((member) => member.id) };
  });
}
