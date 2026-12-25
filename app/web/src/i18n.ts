import { computed, ref } from "vue";
import locales from "./locales.json";

type LocaleTable = Record<string, string>;
type Pack = Record<string, LocaleTable>;

const pack = locales as Pack;
const language = ref("zh-CN");

export function currentLanguage() {
  return language.value;
}

export function isEnglish() {
  return language.value === "en" || language.value.startsWith("en");
}

export function setLanguage(value: string) {
  language.value = value === "en" || value === "en-US" ? "en" : "zh-CN";
}

export function t(key: string, vars: Record<string, string | number> = {}) {
  const table = pack[isEnglish() ? "en" : "zh-CN"] || pack["zh-CN"];
  let text = table[key] || pack["zh-CN"][key] || key;
  for (const [name, value] of Object.entries(vars)) {
    text = text.replace(`{${name}}`, String(value));
  }
  return text;
}

/** 把后端常见中文错误提示按界面语言显示。中英文案集中在 locales.json 的 err.* 中。 */
export function translateError(text: string) {
  const raw = String(text || "");
  if (!raw || !isEnglish()) return raw;
  const en = pack.en || {};
  const zh = pack["zh-CN"] || {};
  for (const key of Object.keys(zh)) {
    if (!key.startsWith("err.")) continue;
    const source = zh[key];
    if (!source) continue;
    if (raw === source) return en[key] || raw;
    if (raw.includes(source) && en[key]) return raw.split(source).join(en[key]);
  }
  return raw;
}

export function kindName(id: string, fallback = "") {
  return t(`kind.${id}`) !== `kind.${id}` ? t(`kind.${id}`) : fallback || id;
}

export function childName(name: string) {
  const key = `child.${name}`;
  const value = t(key);
  return value === key ? name : value;
}

export function topicName(id: string, fallback = "") {
  const key = `topic.${id}`;
  const value = t(key);
  return value === key ? fallback || id : value;
}

export const lang = computed(() => language.value);
