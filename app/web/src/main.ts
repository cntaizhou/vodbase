import { createApp } from "vue";
import TDesign from "tdesign-vue-next";
import App from "./App.vue";
import { router } from "./router";
import "tdesign-vue-next/es/style/index.css";
import "./tdesign-theme.css";
import "./style.css";

const app = createApp(App);
// 全站引入腾讯 TDesign 组件库：注册全部组件，统一主题与中英文 locale 由 App.vue 的 ConfigProvider 提供
app.use(TDesign);
app.use(router).mount("#app");
