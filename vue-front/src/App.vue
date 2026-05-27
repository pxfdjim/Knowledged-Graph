<template>
  <router-view v-slot="{ Component }">
    <keep-alive :include="['GisMap', 'Topology']">
      <component :is="Component" />
    </keep-alive>
  </router-view>
</template>