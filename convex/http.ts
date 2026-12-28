import { registerStaticRoutes } from "@convex-dev/static-hosting";
import { httpRouter } from "convex/server";
import { components } from "./_generated/api";

const http = httpRouter();

// The Google component mounts its callback under /oauth/google in convex.config.ts.
// The mounted routes take precedence over the root static catch-all.
registerStaticRoutes(http, components.staticHosting);

export default http;
