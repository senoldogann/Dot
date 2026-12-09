// The words of a chat's tasks (item 2013): how a task stands, how many are open, and what the toast says of where a
// message went. Pure, so that it runs under Node without a page (tests/js/tasks.test.js); tasks.js draws them.

import { t } from "./i18n.js";
import { shownStatus } from "./runoutcome.js";

/**
 * A task of the chat, as the daemon lists it (`ChatTaskView`).
 * @typedef {object} ChatTask
 * @property {string} thread_id
 * @property {string} title
 * @property {string} run_id
 * @property {string} status
 * @property {string | null} [end_reason] why its newest run ended as the store keeps it (item 2981); absent from an older daemon
 * @property {"working" | "waits" | "ended"} state
 * @property {boolean} own
 * @property {boolean} [unread] its newest run ended after the owner last saw it (item 2756); absent from an older daemon
 * @property {string} agent_id the bot its newest run is of, `dot` for Dot's own (item 2760): its face is the row's
 * @property {string | null} agent_name that bot's name; null once the bot was deleted
 */

/**
 * The tasks of a chat (`TasksView`).
 * @typedef {object} ChatTasks
 * @property {string} chat_id
 * @property {string} chat_title
 * @property {number} cap
 * @property {ChatTask[]} tasks
 */

/**
 * Who works on a task, as its row names it (item 2760): the bot's name the daemon sent, or that the bot is gone.
 * @param {ChatTask} task
 * @returns {string}
 */
export function taskWorker(task) {
  return task.agent_name ?? t("tasks.goneBot");
}

/**
 * What a task's row says of how it stands: working, waiting for you, or how its run ended.
 * @param {ChatTask} task
 * @returns {string}
 */
export function taskStateWords(task) {
  if (task.state === "working") {
    return t("tasks.working");
  }
  if (task.state === "waits") {
    return t("tasks.waits");
  }
  if (task.status === "cancelled") {
    return t("tasks.stopped");
  }
  // A run only the goal check's own trouble failed is a finished answer here, as in the chat (item 2981).
  return shownStatus(task.status, task.end_reason) === "failed" ? t("tasks.failed") : t("tasks.done");
}

/**
 * How many tasks of the chat want a look: at work, waiting for you, or a task of its own that ended unseen (item 2756:
 * the way to it, as the phone's `capsuleTaskCount`). The phone's capsule counts these.
 * @param {ChatTask[]} tasks
 */
export function capsuleTasks(tasks) {
  return tasks.filter((task) => task.state !== "ended" || (task.unread === true && !task.own)).length;
}

/**
 * How many of the chat's own tasks (not the chat itself) ended unseen (item 2756): the capsule's segment says so.
 * @param {ChatTask[]} tasks
 */
export function unreadTasks(tasks) {
  return tasks.filter((task) => task.unread === true && !task.own).length;
}

/**
 * How many tasks of the chat are open: at work, or waiting for you. The line counts these.
 * @param {ChatTask[]} tasks
 */
export function openTasks(tasks) {
  return tasks.filter((task) => task.state !== "ended").length;
}

/**
 * The words of the toast that says where a message sent to a chat with several tasks went (`QueueView.routed`), and
 * whether it offers the way to that task and **Move**; null when nothing need be said (it went where it was sent).
 * @param {{ kind: string, thread_id: string, run_id: string | null, message_id: string | null }} routed
 * @param {string} here the thread of the page
 * @param {string} chatId the chat of the page
 * @param {string} title the task's title
 * @returns {{ text: string, open: boolean, move: boolean } | null}
 */
export function routedWords(routed, here, chatId, title) {
  if (routed.kind === "stopped") {
    return { text: routed.thread_id === chatId && routed.run_id === null ? t("tasks.stoppedAll") : t("tasks.stoppedOne", { task: title }), open: false, move: false };
  }
  if (routed.kind === "new") {
    return { text: t("tasks.started", { task: title }), open: true, move: routed.run_id !== null };
  }
  if (routed.thread_id === here) {
    return null;
  }
  // A steer went into a run already at work on its own task: Move would stop that run, so it is not offered.
  const moves = routed.kind !== "steered" && (routed.message_id !== null || routed.run_id !== null);
  return { text: t("tasks.sent", { task: title }), open: true, move: moves };
}
