import { createApp } from "vue";
import { Button, Dialog, Icon, Input, Option, Select, StepItem, Steps, Tag, Textarea } from "tdesign-vue-next";
import App from "./App.vue";
import { router } from "./router";
import "tdesign-vue-next/es/style/index.css";
import "./tdesign-theme.css";
import "./style.css";

const app = createApp(App);
[Button, Dialog, Icon, Input, Option, Select, StepItem, Steps, Tag, Textarea].forEach((component) => app.use(component));
app.use(router).mount("#app");
