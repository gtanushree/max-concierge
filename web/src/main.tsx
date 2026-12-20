import { createRoot } from "react-dom/client";
import "@fontsource-variable/google-sans-flex";
import { Chat } from "./max/Chat";
import { Site } from "./site/Site";
import "./max/max.css";
import "./site/site.css";

// "/max" is the conversation on its own; everything else is the Maximize-style site with Max docked in it.
const alone = location.pathname === "/max";
createRoot(document.getElementById("root")!).render(alone ? <Chat /> : <Site />);
