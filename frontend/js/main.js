import { startApp } from './app.js';

startApp().catch(e => {
  document.body.textContent = `BasisArbitrager failed to start: ${e.message}`;
  console.error(e);
});
