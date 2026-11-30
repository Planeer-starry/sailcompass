<template>
  <div class="mobile-menu">
    <button
      class="hamburger"
      type="button"
      :aria-expanded="open"
      aria-label="菜单"
      @click="open = !open"
    >
      <span></span>
      <span></span>
      <span></span>
    </button>

    <nav v-if="open" class="drawer" aria-label="移动导航">
      <ul class="nav-list">
        <li v-for="link in links" :key="link.to">
          <router-link class="nav-link" :to="link.to" @click="open = false">{{ link.label }}</router-link>
        </li>
      </ul>
    </nav>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const open = ref(false)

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
/* ≥768px 隐藏；<768px 显示汉堡与抽屉。 */
.mobile-menu {
  display: none;
}

@media (max-width: 767px) {
  .mobile-menu {
    display: block;
  }
}

.hamburger {
  position: fixed;
  top: var(--sp-2);
  left: var(--sp-2);
  z-index: 40;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: var(--sp-1);
  width: var(--h-control);
  height: calc(var(--h-control) - var(--sp-2) * 2);
  padding: 0 var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  cursor: pointer;
}

.hamburger span {
  display: block;
  height: 2px;
  background: var(--c-ink);
}

.drawer {
  position: fixed;
  top: var(--h-control);
  left: 0;
  z-index: 39;
  width: 75vw;
  max-width: var(--sidebar-w);
  padding: var(--sp-4) var(--sp-2);
  background: var(--c-card);
  border-right: 1px solid var(--c-line);
  border-bottom: 1px solid var(--c-line);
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

.nav-link.router-link-active {
  background: var(--c-selected);
  color: var(--c-primary);
  font-weight: 600;
}
</style>