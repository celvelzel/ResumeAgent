import { createRoot } from "react-dom/client";
import { DemoApp } from "./demo";
import { LiveApp } from "./live-app";
import "./style.css";

const root = createRoot(document.getElementById("root")!);
// `?demo` keeps the synthetic prototype reachable without a bridge.
root.render(location.search.includes("demo") ? <DemoApp /> : <LiveApp />);
