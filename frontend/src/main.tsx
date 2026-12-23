import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { savedTheme } from "./context/AuthContext";
import "./index.css";

document.documentElement.classList.toggle("dark", savedTheme());

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
