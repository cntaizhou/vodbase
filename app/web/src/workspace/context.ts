import { inject, type InjectionKey } from "vue";
import type { ProjectWorkspace } from "./useProjectWorkspace";

export const WORKSPACE_KEY: InjectionKey<ProjectWorkspace> = Symbol("qianmu-workspace");

export function useWorkspace(): ProjectWorkspace {
  const value = inject(WORKSPACE_KEY);
  if (!value) {
    throw new Error("主工作台数据还没有接上。");
  }
  return value;
}
