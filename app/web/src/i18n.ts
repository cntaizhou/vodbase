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
