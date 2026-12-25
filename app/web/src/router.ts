import { createRouter, createWebHistory } from "vue-router";
import Workbench from "./views/Workbench.vue";
import CreateView from "./views/CreateView.vue";
import ProjectView from "./views/ProjectView.vue";
import ModelsView from "./views/ModelsView.vue";
import SettingsView from "./views/SettingsView.vue";
import CutView from "./views/CutView.vue";
import TemplatesView from "./views/TemplatesView.vue";
import StudioView from "./views/StudioView.vue";
import MultilangView from "./views/MultilangView.vue";
import AssetLibraryView from "./views/AssetLibraryView.vue";
import UsageView from "./views/UsageView.vue";
import OpsView from "./views/OpsView.vue";
import NotificationsView from "./views/NotificationsView.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", component: Workbench },
    { path: "/create", component: CreateView },
    { path: "/templates", component: TemplatesView },
    { path: "/project/:id/studio/:station?", component: StudioView },
    { path: "/project/:id", component: ProjectView },
    { path: "/models", component: ModelsView },
    { path: "/settings", component: SettingsView },
    { path: "/cut", component: CutView },
    { path: "/multilang", component: MultilangView },
    { path: "/assets-library", component: AssetLibraryView },
    { path: "/usage", component: UsageView },
    { path: "/ops", component: OpsView },
    { path: "/notifications", component: NotificationsView },
  ],
});
