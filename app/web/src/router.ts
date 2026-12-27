import { createRouter, createWebHistory } from "vue-router";

let authKnown: boolean | null = null;

export function setAuthKnown(value: boolean | null) {
  authKnown = value;
}

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: () => import("./views/LoginView.vue") },
    { path: "/", component: () => import("./views/Workbench.vue") },
    { path: "/create", component: () => import("./views/CreateView.vue") },
    { path: "/templates", component: () => import("./views/TemplatesView.vue") },
    { path: "/project/:id/studio/:station?", component: () => import("./views/StudioView.vue") },
    { path: "/project/:id", redirect: (to) => `/project/${String(to.params.id)}/studio/home` },
    { path: "/models", component: () => import("./views/ModelsView.vue") },
    { path: "/model-defaults", component: () => import("./views/ModelDefaultsView.vue") },
    { path: "/cost", component: () => import("./views/CostView.vue") },
    { path: "/settings", component: () => import("./views/SettingsView.vue") },
    { path: "/cut", component: () => import("./views/CutView.vue") },
    { path: "/multilang", component: () => import("./views/MultilangView.vue") },
    { path: "/assets-library", component: () => import("./views/AssetLibraryView.vue") },
    { path: "/usage", component: () => import("./views/UsageView.vue") },
    { path: "/ops", component: () => import("./views/OpsView.vue") },
    { path: "/notifications", component: () => import("./views/NotificationsView.vue") },
  ],
});

router.beforeEach(async (to) => {
  if (authKnown === null) {
    try {
      const res = await fetch("/api/auth/me");
      const data = await res.json();
      authKnown = Boolean(data.authenticated);
    } catch {
      authKnown = false;
    }
  }
  if (to.path === "/login") {
    return authKnown ? "/" : true;
  }
  if (!authKnown) {
    return { path: "/login", query: to.fullPath && to.fullPath !== "/" ? { next: to.fullPath } : {} };
  }
  return true;
});
