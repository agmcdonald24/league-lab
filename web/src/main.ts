import "./app.css";
import { mount } from "svelte";
import App from "./App.svelte";
import { captureSsr } from "./lib/ssr";

const target = document.getElementById("app");
if (!target) throw new Error("#app missing");
// SEO-1: a public path arrives with the server's page inside #app (crawlers and readers without JavaScript read it);
// it is kept for the public screen and cleared, so the app's own screen is the only one on the page
captureSsr(target);
mount(App, { target });

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      /* installable without it on most phones; ignore */
    });
  });
}
