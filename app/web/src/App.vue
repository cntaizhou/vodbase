<template>
  <div>
    <header class="page topbar">
      <div>
        <strong class="brand">千幕</strong>
        <div class="muted">第二期 · 宣传广告主流程 · 本机运行</div>
      </div>
      <nav class="row">
        <router-link to="/">工作台</router-link>
        <router-link to="/models">模型管理</router-link>
        <router-link to="/settings">设置</router-link>
      </nav>
    </header>
    <router-view />
  </div>
</template>
