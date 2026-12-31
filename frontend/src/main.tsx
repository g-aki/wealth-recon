import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { installApiTokenInterceptor } from "./utils/apiToken";
import { installDemoFetchInterceptor } from "./utils/demoMode";

installDemoFetchInterceptor();
installApiTokenInterceptor();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
