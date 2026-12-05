import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'../tests/e2e',testMatch:'*.spec.cjs',timeout:120000,workers:1,reporter:'list',
  use:{baseURL:process.env.APP_URL||'http://127.0.0.1:5183',channel:process.env.PLAYWRIGHT_CHANNEL||'chrome',headless:true,viewport:{width:1440,height:950}}});
