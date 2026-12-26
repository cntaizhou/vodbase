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

export type StationGroup = "overview" | "prewrite" | "produce" | "post" | "flow";

export type StationItem = { id: StationId; code: string; name: string; next: string; group: StationGroup };

export const STATION_GROUPS: { id: StationGroup; titleKey: string }[] = [
  { id: "overview", titleKey: "stationGroup.overview" },
  { id: "prewrite", titleKey: "stationGroup.prewrite" },
  { id: "produce", titleKey: "stationGroup.produce" },
  { id: "post", titleKey: "stationGroup.post" },
  { id: "flow", titleKey: "stationGroup.flow" },
];

export const STATIONS: StationItem[] = [
  { id: "home", code: "W0", name: "主工作台", next: "writer", group: "overview" },
  { id: "writer", code: "W1", name: "编剧台", next: "assets", group: "prewrite" },
  { id: "assets", code: "W2", name: "数字资产台", next: "character", group: "prewrite" },
  { id: "character", code: "W3", name: "三维资产台", next: "previs", group: "prewrite" },
  { id: "previs", code: "W12", name: "预演台", next: "storyboard", group: "prewrite" },
  { id: "storyboard", code: "W4", name: "分镜台", next: "director", group: "prewrite" },
  { id: "director", code: "W5", name: "导演拍摄台", next: "generate", group: "prewrite" },
  { id: "canvas", code: "W6", name: "画布台", next: "generate", group: "produce" },
  { id: "generate", code: "W7", name: "画面生成台", next: "code", group: "produce" },
  { id: "code", code: "W13", name: "代码动画台", next: "voice", group: "produce" },
  { id: "voice", code: "W8", name: "配音字幕台", next: "timeline", group: "post" },
  { id: "timeline", code: "W9", name: "剪辑时间线台", next: "export", group: "post" },
  { id: "export", code: "W10", name: "导出台", next: "publish", group: "post" },
  { id: "publish", code: "W14", name: "海外发布", next: "", group: "post" },
  { id: "capabilities", code: "W11", name: "能力库与我的流程", next: "writer", group: "flow" },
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

export function stationCode(id: string) {
  return STATIONS.find((item) => item.id === id)?.code || "";
}

export function nextStation(id: string) {
  return STATIONS.find((item) => item.id === id)?.next || "home";
}
