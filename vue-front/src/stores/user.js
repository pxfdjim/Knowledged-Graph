import { defineStore } from 'pinia'

export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('token') || ''
  }),
  actions: {
    login() {
      this.token = 'logged_in'
      localStorage.setItem('token', 'logged_in')
    },
    logout() {
      this.token = ''
      localStorage.removeItem('token')
    }
  }
})