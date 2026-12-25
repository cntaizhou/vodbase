import { createRouter, createWebHistory } from "vue-router";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", component: () => import("./views/Workbench.vue") },
    { path: "/create", component: () => import("./views/CreateView.vue") },
    { path: "/templates", component: () => import("./views/TemplatesView.vue") },
    { path: "/project/:id/studio/:station?", component: () => import("./views/StudioView.vue") },
    { path: "/project/:id", redirect: (to) => `/project/${String(to.params.id)}/studio/home` },
    { path: "/models", component: () => import("./views/ModelsView.vue") },
    { path: "/settings", component: () => import("./views/SettingsView.vue") },
    { path: "/cut", component: () => import("./views/CutView.vue") },
    { path: "/multilang", component: () => import("./views/MultilangView.vue") },
    { path: "/assets-library", component: () => import("./views/AssetLibraryView.vue") },
    { path: "/usage", component: () => import("./views/UsageView.vue") },
    { path: "/ops", component: () => import("./views/OpsView.vue") },
    { path: "/notifications", component: () => import("./views/NotificationsView.vue") },
  ],
});
