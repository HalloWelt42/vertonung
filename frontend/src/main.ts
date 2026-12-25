import "appkern-oberflaeche/stil.css";
import "appkern-oberflaeche/werkheft.css";
import "./transkription/stil/transkription.css";
import "./stil/vertonung.css";
import "./stil/notizen.css";
import { mount } from "svelte";
import App from "./App.svelte";
import { mikrofonFuer } from "./lib/mikrofon.svelte";

mikrofonFuer("notiz");

mount(App, { target: document.getElementById("app")! });
