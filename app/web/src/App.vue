<template>
  <div>
    <header class="page topbar">
      <div>
        <strong class="brand">千幕</strong>
        <div class="muted">第四期 · 成片审阅返工和交付 · 本机运行</div>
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
