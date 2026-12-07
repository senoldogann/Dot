// The Mac at a glance (item 2834): what the daemon's `GET /api/system/stats` says, read into the three rows of the
// details panel (CPU, Memory, Disk) as the words and the bars' fill they show. Pure, so the node tests read it
// (macstats.js draws the rows and polls). Memory is counted in 1024s, as the Mac's own memory is named (a "16 GB" Mac);
// the disk in 1000s, as Finder and About This Mac count it.

const MEMORY_BASE = 1024;
const DISK_BASE = 1000;
const UNITS = ["MB", "GB", "TB"];

/**
 * The stats as the daemon sent them, or null when they are not the shape the rows can read.
 * @param {unknown} raw
 * @returns {{ cpu_percent: number, memory_used_bytes: number, memory_total_bytes: number, disk_free_bytes: number,
 *   disk_total_bytes: number, volume: string } | null}
 */
export function readStats(raw) {
  if (raw === null || typeof raw !== "object") {
    return null;
  }
  const numbers = ["cpu_percent", "memory_used_bytes", "memory_total_bytes", "disk_free_bytes", "disk_total_bytes"];
  for (const key of numbers) {
    const value = /** @type {Record<string, unknown>} */ (raw)[key];
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
      return null;
    }
  }
  const volume = /** @type {Record<string, unknown>} */ (raw).volume;
  return /** @type {never} */ ({ ...raw, volume: typeof volume === "string" ? volume : "" });
}

/**
 * `part` of `whole` as a fraction from 0 to 1 (0 when there is no whole).
 * @param {number} part
 * @param {number} whole
 */
export function fraction(part, whole) {
  return whole > 0 ? Math.min(Math.max(part / whole, 0), 1) : 0;
}

/**
 * A size in the unit that reads best, one decimal: "10.3 GB", "1.0 TB"; under a gigabyte, megabytes ("512.0 MB"). The
 * number is written as `locale` writes it ("10,3 GB" in Turkish).
 * @param {number} bytes
 * @param {number} base 1024 or 1000
 * @param {string | undefined} locale
 */
export function formatSize(bytes, base, locale) {
  // MB, GB and TB are the second, third and fourth powers of the base.
  const index = bytes < base ** 3 ? 0 : bytes >= base ** 4 ? 2 : 1;
  const figure = bytes / base ** (index + 2);
  const digits = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `${digits.format(figure)} ${UNITS[index]}`;
}

/**
 * The three rows of the stats: each its bar's `ratio` (0 to 1) and the figures its words are made of, as `locale` writes
 * them. CPU: the load; Memory: used over all; Disk: the share used (its words say what is free).
 * @param {NonNullable<ReturnType<typeof readStats>>} stats
 * @param {string | undefined} locale
 */
export function statRows(stats, locale) {
  const whole = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  const cpu = Math.min(Math.max(stats.cpu_percent, 0), 100);
  return {
    cpu: { ratio: cpu / 100, percent: whole.format(Math.round(cpu)), value: Math.round(cpu) },
    memory: {
      ratio: fraction(stats.memory_used_bytes, stats.memory_total_bytes),
      used: formatSize(stats.memory_used_bytes, MEMORY_BASE, locale),
      total: formatSize(stats.memory_total_bytes, MEMORY_BASE, locale),
    },
    disk: {
      ratio: 1 - fraction(stats.disk_free_bytes, stats.disk_total_bytes),
      free: formatSize(stats.disk_free_bytes, DISK_BASE, locale),
      total: formatSize(stats.disk_total_bytes, DISK_BASE, locale),
      volume: stats.volume,
    },
  };
}
