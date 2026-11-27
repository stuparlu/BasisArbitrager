import { startApp } from './app.js';

startApp().catch(e => {
  document.body.textContent = `trade-hydra failed to start: ${e.message}`;
  console.error(e);
});
