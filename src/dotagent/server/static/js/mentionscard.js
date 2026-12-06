// Your posts (item 2144), a section of Settings › Channels: a post or comment the owner writes on X or LinkedIn from
// their own account with the trigger ("@Dot" by default) becomes a message in a chat "From X" or "From LinkedIn". The
// card has the switch (off until the owner turns it on), their handles, the trigger, how often Dot looks, how each
// platform's last look went with Check now, and the posts taken. A handle names whose posts run as the owner's words,
// so it is set on the Mac alone: on a phone the handles are shown, not edited (the daemon refuses a phone's change).

import { experimentalBadge } from "./experimental.js";
import { api, holdsPhoneKey } from "./api.js";
import { el } from "./dom.js";
import { icon } from "./icons.js";
import { t } from "./i18n.js";
import { errorPanel, loadingPanel, setCard, setRow, setSection, switchRowSetting } from "./panels.js";
import { attempt, toast } from "./ui.js";

const PLATFORM_NAMES = { x: "X", linkedin: "LinkedIn" };

function clockTime(seconds) {
  return new Date(seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** A text field of the card, kept through every drawing of it so that what is typed is not lost. */
function field(label, placeholder, maxlength) {
  return el("input", {
    class: "input",
    type: "text",
    placeholder,
    "aria-label": label,
    autocomplete: "off",
    autocapitalize: "off",
    spellcheck: "false",
    maxlength: String(maxlength),
  });
}

/**
 * The Your posts section, drawn into the element it returns and read again by `refresh()`; `dispose()` ends it.
 * @returns {{ element: HTMLElement, refresh: () => Promise<void>, dispose: () => void }}
 */
export function mentionsCard() {
  const phone = holdsPhoneKey();
  const holder = el("div", { class: "stack" }, loadingPanel());
  let current = null;
  let disposed = false;
  const xField = field(t("mentions.xHandle"), t("mentions.xHandlePlaceholder"), 200);
  const linkedinField = field(t("mentions.linkedinProfile"), t("mentions.linkedinPlaceholder"), 300);
  const triggerField = field(t("mentions.trigger"), t("mentions.triggerPlaceholder"), 40);
  const minutesField = el("input", {
    class: "input",
    type: "number",
    min: "2",
    max: "120",
    step: "1",
    "aria-label": t("mentions.minutes"),
  });
  for (const handle of [xField, linkedinField]) {
    handle.disabled = phone;
  }

  function settingsOf(view, enabled) {
    return {
      enabled,
      x_handle: phone ? view.settings.x_handle : xField.value,
      linkedin_handle: phone ? view.settings.linkedin_handle : linkedinField.value,
      trigger: triggerField.value,
      minutes: Number(minutesField.value),
    };
  }

  async function save(enabled, done) {
    const next = await api.put("/mentions", settingsOf(current, enabled));
    if (disposed) {
      return;
    }
    current = next;
    fill();
    paint();
    toast("ok", done);
  }

  /** The fields as the daemon keeps the settings, when the card is first drawn and after a save. */
  function fill() {
    xField.value = current.settings.x_handle === "" ? "" : `@${current.settings.x_handle}`;
    linkedinField.value = current.settings.linkedin_handle;
    triggerField.value = current.settings.trigger;
    minutesField.value = String(current.settings.minutes);
  }

  const saveButton = el("button", { class: "btn sm primary", type: "button" }, icon("check"), el("span", null, t("mentions.save")));
  saveButton.addEventListener("click", () =>
    attempt(async () => {
      saveButton.disabled = true;
      try {
        await save(current.settings.enabled, t("mentions.saved"));
      } finally {
        saveButton.disabled = false;
      }
    }),
  );
  const checkButton = el("button", { class: "btn sm", type: "button" }, icon("refresh"), el("span", null, t("mentions.checkNow")));
  checkButton.addEventListener("click", () =>
    attempt(async () => {
      checkButton.disabled = true;
      try {
        const result = await api.post("/mentions/check", {});
        if (disposed) {
          return;
        }
        current = result.view;
        paint();
        const posted = result.outcomes.reduce((sum, outcome) => sum + outcome.posted, 0);
        const failed = result.outcomes.find((outcome) => outcome.error !== null);
        if (failed !== undefined) {
          toast("error", failed.error);
        } else {
          toast("ok", posted === 0 ? t("mentions.nothingNew") : t("mentions.postedCount", { count: posted }));
        }
      } finally {
        checkButton.disabled = false;
      }
    }),
  );

  function platformRow(platform) {
    const name = PLATFORM_NAMES[platform.platform];
    const state =
      platform.handle === ""
        ? t("mentions.noHandle")
        : platform.error !== null
          ? platform.error
          : platform.looked_at === null
            ? t("mentions.notLookedYet")
            : t("mentions.lookedAt", { time: clockTime(platform.looked_at), last: platform.last });
    const row = setRow({ title: name, lead: state });
    if (platform.error !== null) {
      row.querySelector(".set-row-lead")?.classList.add("error-text");
    }
    return row;
  }

  function pickedRow(picked) {
    const name = PLATFORM_NAMES[picked.platform];
    const link = el("a", { href: picked.url, target: "_blank", rel: "noopener noreferrer" }, picked.text.slice(0, 140));
    const chat =
      picked.run_id === null
        ? null
        : el("a", { class: "btn sm", href: `#/runs/${picked.run_id}` }, icon("message"), el("span", null, t("mentions.openTheChat")));
    return setRow({
      title: `${name} · ${clockTime(picked.at)}`,
      lead: picked.error === null ? "" : picked.error,
      control: chat,
      body: el("p", { class: "hint" }, link),
    });
  }

  function paint() {
    const view = current;
    const toggle = switchRowSetting({
      label: t("mentions.switch"),
      hint: t("mentions.switchHint", { trigger: view.settings.trigger }),
      read: () => view.settings.enabled,
      write: async (on) => {
        await save(on, on ? t("mentions.switchedOn") : t("mentions.switchedOff"));
      },
      onToggled: () => toggle.paint(),
    });
    toggle.paint();
    const fields = setRow({
      title: t("mentions.whoseAndWhat"),
      lead: phone ? t("mentions.handlesOnTheMac") : t("mentions.onlyYourOwnAccounts"),
      body: el(
        "div",
        { class: "channel-body mentions-fields" },
        el("label", { class: "field" }, el("span", { class: "field-label" }, t("mentions.xHandle")), xField),
        el("label", { class: "field" }, el("span", { class: "field-label" }, t("mentions.linkedinProfile")), linkedinField),
        el("label", { class: "field" }, el("span", { class: "field-label" }, t("mentions.trigger")), triggerField),
        el("label", { class: "field" }, el("span", { class: "field-label" }, t("mentions.minutes")), minutesField),
        el("div", { class: "row" }, saveButton),
      ),
    });
    const safety = el("div", { class: "set-row" }, el("div", { class: "note" }, icon("shield"), el("span", null, t("mentions.othersNeverInstruct"))));
    const card = setCard(toggle.element, fields, ...view.platforms.map(platformRow), safety);
    card.setAttribute("role", "group");
    card.setAttribute("aria-label", t("mentions.title"));
    const picked =
      view.picked.length === 0
        ? null
        : setSection({ title: t("mentions.taken"), lead: t("mentions.takenLead"), body: setCard(...view.picked.slice(0, 10).map(pickedRow)) });
    holder.replaceChildren(setSection({ title: [t("mentions.title"), " ", experimentalBadge()], lead: t("mentions.lead"), actions: checkButton, body: card }), ...(picked === null ? [] : [picked]));
    checkButton.disabled = !view.settings.enabled;
  }

  async function refresh() {
    let next;
    try {
      next = await api.get("/mentions");
    } catch (error) {
      if (!disposed) {
        holder.replaceChildren(errorPanel(error, () => attempt(refresh)));
      }
      return;
    }
    if (disposed) {
      return;
    }
    const first = current === null;
    current = next;
    if (first) {
      fill();
    }
    paint();
  }

  return {
    element: holder,
    refresh,
    dispose: () => {
      disposed = true;
    },
  };
}
