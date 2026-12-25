import { t } from "../i18n";

export type StationId =
  | "home"
  | "writer"
  | "assets"
  | "character"
  | "previs"
  | "storyboard"
  | "director"
  | "canvas"
  | "generate"
  | "code"
  | "voice"
  | "timeline"
  | "export"
  | "publish"
  | "capabilities";

export type StationItem = { id: StationId; code: string; name: string; next: string };

export const STATIONS: StationItem[] = [
  { id: "home", code: "W0", name: "主工作台", next: "writer" },
  { id: "writer", code: "W1", name: "编剧台", next: "assets" },
  { id: "assets", code: "W2", name: "数字资产台", next: "character" },
  { id: "character", code: "W3", name: "三维资产台", next: "previs" },
  { id: "previs", code: "W12", name: "预演台", next: "storyboard" },
  { id: "storyboard", code: "W4", name: "分镜台", next: "director" },
  { id: "director", code: "W5", name: "导演拍摄台", next: "generate" },
  { id: "canvas", code: "W6", name: "画布台", next: "generate" },
  { id: "generate", code: "W7", name: "画面生成台", next: "code" },
  { id: "code", code: "W13", name: "代码动画台", next: "voice" },
  { id: "voice", code: "W8", name: "配音字幕台", next: "timeline" },
  { id: "timeline", code: "W9", name: "剪辑时间线台", next: "export" },
  { id: "export", code: "W10", name: "导出台", next: "publish" },
  { id: "publish", code: "W14", name: "海外发布", next: "" },
  { id: "capabilities", code: "W11", name: "能力库与我的流程", next: "writer" },
];

export const TOOL_STATIONS = STATIONS.filter((item) => item.id !== "home");

export function stationLabel(id: string, fallback = "") {
  const key = `station.${id}`;
  const value = t(key);
  return value === key ? fallback || id : value;
}

export function stationName(id: string) {
  return stationLabel(id, STATIONS.find((item) => item.id === id)?.name || id);
}

export function nextStation(id: string) {
  return STATIONS.find((item) => item.id === id)?.next || "home";
}
