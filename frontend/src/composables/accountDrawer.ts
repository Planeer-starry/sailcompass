import type { InjectionKey, Ref } from 'vue'

export const accountDrawerKey: InjectionKey<Ref<boolean>> = Symbol('accountDrawer')
