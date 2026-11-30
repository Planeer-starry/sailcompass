<template>
  <nav class="sidenav" aria-label="主导航">
    <ul class="nav-list">
      <li v-for="link in links" :key="link.to">
        <router-link class="nav-link" :to="link.to">{{ link.label }}</router-link>
      </li>
    </ul>
  </nav>
</template>

<script setup lang="ts">
const links = [
  { to: '/', label: '首页' },
  { to: '/report', label: '报告工作台' },
  { to: '/ask', label: '问答' },
  { to: '/translate', label: '翻译' },
  { to: '/image', label: '图像工坊' },
  { to: '/help', label: '帮助' },
  { to: '/about', label: '关于' },
  { to: '/settings', label: '设置' },
]
</script>

<style scoped>
/* <1200px 隐藏；≥1200px 固定宽度侧栏。 */
.sidenav {
  display: none;
}

@media (min-width: 1200px) {
  .sidenav {
    display: block;
    flex: 0 0 var(--sidebar-w);
    width: var(--sidebar-w);
    align-self: flex-start;
    position: sticky;
    top: var(--h-control);
    height: calc(100vh - var(--h-control));
    overflow-y: auto;
    padding: var(--sp-4) var(--sp-2);
    background: var(--c-card);
    border-right: 1px solid var(--c-line);
  }
}

.nav-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.nav-link {
  display: block;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  text-decoration: none;
}

.nav-link:hover {
  background: var(--c-selected);
  color: var(--c-primary);
}

.nav-link.router-link-active {
  background: var(--c-selected);
  color: var(--c-primary);
  font-weight: 600;
}
</style>