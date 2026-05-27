import { createRouter, createWebHistory } from 'vue-router'
import Home from '../views/Home.vue'
import Login from '../views/Login.vue'
import Register from '../views/Register.vue'
import Layout from '../views/Layout.vue'
import GisMap from '../views/GisMap.vue'
import Topology from '../views/Topology.vue'
import NodeRecognition from '../views/NodeRecognition.vue'

const routes = [
  { path: '/', component: Home },
  { path: '/login', component: Login },
  { path: '/register', component: Register },
  {
    path: '/layout',
    component: Layout,
    children: [
      { path: 'gis', component: GisMap },
      { path: 'topology', component: Topology },
      { path: 'node', component: NodeRecognition }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router