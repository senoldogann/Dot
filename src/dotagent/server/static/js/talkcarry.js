/**
 * The latest call of a page, with whether it is on its way from one run's page of its chat to the next: a call belongs to
 * the chat, not to the page of one run. The request the voice hands to Dot starts a run of the chat, the web goes on at
 * that run (the old page is torn down, the new one drawn), and the call must not end with the page that opened it. The
 * old page marks the call (`carryOn()`) before it goes on; the next page of the same chat takes it over in `createTalk`,
 * a page of another chat ends it there, and the router ends it when the owner leaves for any other page
 * (`endCallOnTheWay()`).
 * @type {{ threadId: string, talk: { dispose(): void }, onTheWay: boolean } | null}
 */
export let latestTalk = null;

/** End the call that was on its way to the chat's next page, which the owner left for a page that is not of the chat. */
export function endCallOnTheWay() {
  if (latestTalk?.onTheWay) {
    latestTalk.onTheWay = false;
    latestTalk.talk.dispose();
  }
}

/** @param {NonNullable<typeof latestTalk>} call */
export function keepTalk(call) {
  latestTalk = call;
}
