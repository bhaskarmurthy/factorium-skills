export interface ServerConfig {
  port: number;
  host: string;
  stripeWebhookSecret: string;
}

export interface RequestContext {
  method: string;
  path: string;
  headers: Record<string, string | undefined>;
  rawBody: string;
}

export interface HttpResponse {
  status: number;
  body: Record<string, unknown>;
}

type RouteHandler = (req: RequestContext) => Promise<HttpResponse>;

export class ApiServer {
  private readonly routes = new Map<string, RouteHandler>();

  constructor(private readonly config: ServerConfig) {}

  register(method: string, path: string, handler: RouteHandler): void {
    this.routes.set(`${method.toUpperCase()} ${path}`, handler);
  }

  async dispatch(req: RequestContext): Promise<HttpResponse> {
    const key = `${req.method.toUpperCase()} ${req.path}`;
    const handler = this.routes.get(key);
    if (!handler) {
      return { status: 404, body: { error: "Not Found" } };
    }
    return handler(req);
  }

  describe(): string {
    return `LedgerPulse API listening on ${this.config.host}:${this.config.port}`;
  }
}

export function createApiServer(config: ServerConfig): ApiServer {
  const server = new ApiServer(config);
  server.register("GET", "/health", async () => ({ status: 200, body: { ok: true } }));
  return server;
}
