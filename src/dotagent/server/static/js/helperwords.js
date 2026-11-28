// The words of a helper's engine (helperrow.js): pure, so they run under Node.

import { modelName } from "./dom.js";
import { levelLabel } from "./efforts.js";
import { providerLabel, providerOf } from "./providers.js";

/**
 * "OpenCode Go · DeepSeek V4.1 Flash · High": the provider's name, the model's and the reasoning level's, each left
 * out when there is none. `model` is a `provider:model` reference, `effort` null for a run with no level. A provider
 * id `providerLabel` does not know raises, as it does in the model picker: the daemon validates custom ids by the same
 * rule, so such an id is a defect to see, not a name to guess.
 * @param {string} model
 * @param {string | null} effort
 */
export function engineWords(model, effort) {
  const provider = providerOf(model);
  return [provider === "" ? "" : providerLabel(provider), modelName(model), effort === null ? "" : levelLabel(effort)]
    .filter((part) => part !== "")
    .join(" · ");
}
