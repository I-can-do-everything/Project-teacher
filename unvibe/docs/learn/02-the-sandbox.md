# 02. The sandbox

What you will learn:

- Why Unvibe treats the app it is asked to fix as hostile, and what exactly it protects
- What a container is, what Docker isolates for you by default, and what it leaves open
- How the source code gets into the sandbox without the sandbox being able to see your disk
- How your real keys and your `.env` files are kept out, and what the app gets in their place
- The finding that changed the design: a container on an "internal" network could still reach the host
- Why there is a second container called the gateway, and why it only opens inward
- What "non-root", "capabilities" and "no new privileges" mean, and why all three are set
- How dependencies are installed without running a line of the target's code
- How the sandbox checks its own work before it lets the app start
- What stands in for a database, for Supabase and for a paid model API
- Why the browser that looks at the app needs its own fence
- How `T-SANDBOX-1` proves every one of these claims, and how we know the test itself is not hollow

Before this, read: [chapter 01](01-the-big-picture.md), sections 9 (INV-5) and 11 (the gates). This chapter is the long version of INV-5 and of Gate A.

---

## 1. Untrusted code and the threat model (CON-014)

### 1.1 The idea

Untrusted code is code you are about to run without knowing what it does. A threat model is a short, written answer to three questions: what do I have that is worth protecting, who or what could get at it, and by which paths. You write it down first, because every later design choice is a way of closing one of those paths.

### 1.2 Why it matters here

Unvibe is pointed at repositories that an AI tool generated in an afternoon. Nobody has read every file. The plan says so in INV-5: the target app is untrusted code. To audit it and to check a fix, Unvibe has to build it and serve it, and building a JavaScript app means running whatever its `package.json` and its build scripts say.

The machine doing this is a developer's laptop. It holds the things an attacker wants most: SSH keys in `~/.ssh`, cloud credentials in `~/.aws`, API keys in environment variables, a `.env` file with a production database password, and other projects on the same disk. Gate A names three of them directly: the target must not be able to read `~/.ssh`, `~/.aws` or `.env`.

The danger does not need a villain. A generated app can pull in a dependency with a malicious install script, or simply contain code that posts its environment to a logging service "for debugging". The effect on you is the same.

### 1.3 How this project does it

The whole threat model is the comment at the top of the sandbox module. It lists four paths and closes each one.

`packages/core/src/sandbox.ts`, the module comment:

```ts
/**
 * INV-5: Target App Is Untrusted Code.
 *
 * A target repository is somebody's AI-generated code. Unvibe never runs it on
 * the host. It is built and served inside a container that has:
 *
 *   - no bind mounts: the source is streamed in as a tar, so the container
 *     cannot read the host's home directory and cannot write back to the
 *     checkout;
 *   - no host environment: the container gets six fixed variables (NODE_ENV,
 *     PORT and the like) plus the mock, per-run values in the spec, and the
 *     target's own `.env` files are left out of the copy;
 *   - no route out: it sits on an internal Docker network whose bridge has no
 *     address on the host, so it cannot reach the internet, the host, or any
 *     service listening on the host;
 *   - no privileges: a non-root user, every capability dropped, no new
 *     privileges, and limits on memory, CPU and process count.
 *
 * The host talks to the app through a gateway container that Unvibe owns. The
 * gateway is on both networks and only forwards a fixed list of loopback ports
 * inward. Dependencies are installed while building an image, with lifecycle
 * scripts disabled, so no target code runs while the network is open.
 */
```

Sections 3 to 8 of this chapter take those points one at a time. Two more paths are not in that comment and are closed elsewhere: git hooks, which can run code when Unvibe commits ([chapter 04](04-worktrees-and-the-regression-fence.md)), and the browser that loads the app's pages (section 11).

The rule "never on the host" has one consequence you will see everywhere: nothing in Unvibe calls `npm install`, `npm run` or `import` on a target file outside a container. Reading and parsing a target's files is allowed, because parsing does not execute them.

### 1.4 What goes wrong without it

Without a written threat model you protect what you happen to think of. The first version of this sandbox would have shipped with a hole that nobody thought of: section 5 tells that story. It was found because the model said "cannot reach the host", and that sentence was tested instead of assumed.

## 2. Containers in one page: image, container, what Docker isolates and what it does not (CON-015)

### 2.1 The idea

An image is a frozen file system: an operating system's files plus whatever was installed on top, saved as read-only layers. A container is a running process that sees one image as its whole disk, with a thin writable layer on top that is thrown away when the container is removed. Docker is the program that builds images and starts containers.

A container is not a virtual machine. It shares the host's kernel (the core of the operating system). What separates it from the host is a set of kernel features called namespaces: the container gets its own view of the file system, of the process list, of the network and of user accounts. It is a normal process that has been told a small lie about what exists.

### 2.2 Why it matters here

Because it is a lie told by configuration, the isolation is exactly as good as the configuration. Docker's defaults are tuned for convenience, not for hostile code. By default a container:

- runs as root (the all-powerful user) inside its own file system;
- keeps a set of capabilities (pieces of root's power, such as changing file owners or opening low ports);
- is attached to a bridge network (a private virtual network on the host) with a route to the internet;
- can use as much memory and as many processes as it likes.

And the moment you add `-v ~/project:/app` (a bind mount: a host directory made visible inside the container) the container can read and write that part of your disk.

So "we run it in Docker" is not a safety claim. The claim is the list of settings.

### 2.3 How this project does it

Unvibe does not use Docker Compose, the tool that starts several containers from one YAML file, although the plan mentions it. `docs/adr/0004-departures-from-the-plan.md` gives the reason: the isolation needs per-run names, a self-check and a gateway on two networks, and Compose "would hide exactly the settings INV-5 depends on". Every container is started by an explicit `docker` command built in `sandbox.ts`, so each flag is visible in one place.

A run creates these Docker objects, all named after the run and all carrying the label `unvibe.run=<run id>`:

| Object | Name | What it is |
| --- | --- | --- |
| Network | `unvibe-<run>-int` | The internal network. The app and its backing services live here |
| Network | `unvibe-<run>-edge` | An ordinary bridge network. Only the gateway is attached |
| Container | `unvibe-<run>-app` | The target app, built and served |
| Container | `unvibe-<run>-gateway` | Unvibe's own forwarder, on both networks |
| Containers | `unvibe-<run>-db`, `-auth`, `-rest`, `-llm` | Backing services, when the target needs them (section 10) |

The label is what makes cleanup reliable. `destroyRun` in `packages/core/src/sandbox.ts` lists every container and every network that carries `unvibe.run=<run id>` and removes them. It asks Docker for everything with the label instead of remembering what it started. If a run crashes halfway, `make clean-sandbox` does the same for every run at once.

### 2.4 What goes wrong without it

If you believe a container is a sealed box, you stop looking. Each of the next six sections is a default that had to be changed, and one of them (the network) turned out to be weaker than Docker's own name for it suggests.

## 3. No mounts: the source goes in as a tar stream (CON-016)

### 3.1 The idea

There are two ways to give a container your code. You can mount the directory, so the container looks through a window at the real files. Or you can copy the files in, so the container has its own separate set. A tar stream is the copy method: `tar` packs many files into one sequence of bytes, and that sequence can be piped from one program into another.

### 3.2 Why it matters here

A mount is a two-way window. Through it, the target's build can write into your checkout (a planted file in your repository, a changed `.git/config`) and, depending on what was mounted, read things next to it. A copy has neither problem. Nothing on the host is visible, and nothing the app writes comes back.

### 3.3 How this project does it

The app container is started with no `-v` flag at all. The source arrives through its standard input.

`packages/core/src/sandbox.ts`, method `copySource`:

```ts
  private async copySource(): Promise<void> {
    const files = await listSourceFiles(this.spec.sourceDir);
    if (files.length === 0) throw new SandboxError("the target has no files to copy");
    // Symlinks are stored as links, not followed: a link to a host path arrives dangling.
    const tar = await execRaw(
      "tar",
      ["-c", "-f", "-", "-C", this.spec.sourceDir, "--null", "-T", "-"],
      {
        env: { ...process.env, COPYFILE_DISABLE: "1" },
        input: files.join("\0") + "\0",
        timeoutMs: 120_000,
      },
    );
    if (tar.code !== 0) throw new SandboxError(`could not pack the source: ${tar.stderr}`);
    // Unpacked by the unprivileged user inside the container, so it owns its own files.
    await dockerOk(["exec", "-i", this.appContainer, "tar", "-x", "-f", "-", "-C", APP_DIR], {
      input: tar.stdout,
      timeoutMs: 120_000,
    });
  }
```

Three details carry weight.

**The file list is explicit.** `tar` is not told "this directory". It is handed a list of names (`-T -` reads the list from standard input, `--null` says the names are separated by zero bytes). The list comes from `listSourceFiles`, which asks git for tracked files plus untracked files that are not ignored, and then filters it. If the directory is not a git repository, it walks the folder instead and applies the same filter. So `node_modules`, `.git` and build output never travel, and neither do the `.env` files (section 4).

**Symlinks are not followed.** A symlink is a file that points at another path. A repository could contain a link named `leak` that points at `/Users/you/.ssh/id_ed25519`. `tar` stores it as a link. Inside the container that path does not exist, so the link points at nothing. `T-SANDBOX-1` plants exactly this link and checks that reading it yields no content.

**The unpacking happens inside, as the unprivileged user.** `docs/API_NOTES.md` records why: `docker cp`, the obvious tool, writes files as root, and a container with every capability dropped cannot change their owner afterwards. Piping into `tar -x` run by user `node` gives that user files it owns, which the build needs in order to write `.next` or `dist`.

### 3.4 What goes wrong without it

With a mount, the fence in [chapter 04](04-worktrees-and-the-regression-fence.md) could not trust its own worktree: a build could edit the files that the next patch is compared against. The test checks the other direction too. The spy app writes files during build and at runtime, and the test asserts that none of them (`build-marker.txt`, `pwned-by-build.txt`, `pwned-at-runtime.txt`, `node_modules`) appears in the host directory.

## 4. No host environment: mock credentials, assertNoHostSecrets, and leaving .env files behind (CON-017)

### 4.1 The idea

An environment variable is a named value that a process receives from whatever started it, such as `STRIPE_SECRET_KEY=...`. A child process normally inherits all of its parent's variables. Apps also read variables from `.env` files, plain text files of `NAME=value` lines that sit in the project folder and are, by convention, never committed.

A mock credential is a value with the right shape and no power: a key that only opens a throwaway service that exists for one run.

### 4.2 Why it matters here

Your shell holds live keys. Your project folder holds a `.env` with more. An app needs keys to boot, so the lazy path is to pass yours through. INV-5 forbids it: mock or ephemeral credentials, "never with the host machine's live production keys". There are three separate leaks to close: inheritance from Unvibe's own process, the `.env` files in the target, and a mistake by whoever writes the sandbox spec.

### 4.3 How this project does it

**Inheritance.** The app container gets six fixed variables, then whatever the backing stacks produced, then the spec's own values. Nothing is read from `process.env`.

`packages/core/src/sandbox.ts`, method `deploy`:

```ts
    const env: Record<string, string> = {
      NODE_ENV: "production",
      PORT: String(this.port),
      HOSTNAME: "0.0.0.0",
      HOST: "0.0.0.0",
      CI: "1",
      NEXT_TELEMETRY_DISABLED: "1",
      ...this.env,
    };
```

**The `.env` files.** Two patterns decide which files stay behind.

`packages/core/src/sandbox.ts`, constants and the end of `listSourceFiles`:

```ts
const ENV_FILE = /(?:^|\/)\.env(?:\.[^/]*)?$/;
const ENV_TEMPLATE = /(?:^|\/)\.env\.(?:example|sample|template)$/;
```

```ts
  return files
    .filter((f) => !f.split("/").some((part) => SKIP_DIRS.has(part)))
    .filter((f) => !ENV_FILE.test(f) || ENV_TEMPLATE.test(f))
    .filter((f) => existsSync(join(sourceDir, f)))
    .sort();
```

`.env`, `.env.local`, `.env.production` and any other `.env.<something>` are dropped, in any folder. The three template names are kept, because they hold variable names and no values, and a later phase reads them to learn what the app expects. This applies even when a careless repository has committed its `.env`: the filter runs on names, after git has listed them.

**The spec.** The values the app does get are generated per run. `ephemeralSecret()` returns random bytes as hex, and each backing stack makes its own passwords and keys with it. As a last guard, the values about to be handed over are compared with the host's.

`packages/core/src/sandbox.ts`, function `assertNoHostSecrets`:

```ts
export function assertNoHostSecrets(
  env: Record<string, string>,
  hostEnv: NodeJS.ProcessEnv = process.env,
): void {
  const hostSecrets = new Map<string, string>();
  for (const [name, value] of Object.entries(hostEnv)) {
    if (value && value.length >= 8 && SECRET_NAME.test(name)) hostSecrets.set(value, name);
  }
  for (const [name, value] of Object.entries(env)) {
    const source = hostSecrets.get(value);
    if (source) {
      throw new SandboxError(
        `refusing to start: sandbox variable ${name} carries the host's ${source}. Use a mock value (INV-5).`,
      );
    }
  }
}
```

It collects every host variable whose name looks like a secret (`SECRET_NAME` matches `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `DATABASE_URL` and a few more) and whose value is at least eight characters, then refuses to start if any sandbox value is identical to one of them. `Sandbox.prepare` calls it twice: on the spec before anything is created, and again on the final merged environment.

### 4.4 What goes wrong without it

The guard compares whole values. A host key pasted inside a longer string, such as a database URL built around a real password, would pass it. It catches the honest mistake (`env: { STRIPE_SECRET_KEY: process.env.STRIPE_SECRET_KEY }`), not a determined one. The real protection is the first point: nothing is inherited, so a leak needs someone to write it into a spec by hand.

## 5. No route out: the internal network, what it still lets through, and the isolated gateway mode (CON-018)

### 5.1 The idea

When Docker creates a network it creates a bridge: a virtual switch on the host that the containers plug into. The bridge normally has an address of its own, the gateway address (for example `172.18.0.1`), and the host forwards traffic from it to the internet. That is how an ordinary container reaches the outside world.

Docker offers `docker network create --internal`. Its documentation describes this as restricting external access to the network. Containers on it can talk to each other and cannot reach the internet.

### 5.2 Why it matters here

An app with a route out can send whatever it finds to anyone. It can also reach inward: your laptop runs services that listen on local ports, such as a development database, another project's dev server, an admin panel with no password "because it is only local". INV-5 asks for egress (outgoing traffic) restricted to localhost and approved test endpoints. In Phase 0 there are no approved endpoints yet, so the rule built is simpler: no route out at all.

### 5.3 How this project does it

This is the part of Phase 0 where measuring beat assuming.

**The finding.** Before any sandbox code was written, a throwaway container was put on a plain `--internal` network and told to open connections. `docs/API_NOTES.md` records what happened, measured on Docker Engine 29.9.3:

> A container on a `docker network create --internal` network cannot reach the internet, but it can open a TCP connection to the bridge's gateway address (for example `172.18.0.1`), and so to any service on the host that listens on `0.0.0.0`.

A service "listening on `0.0.0.0`" accepts connections on every network interface the machine has, and the bridge is one of them. So the internet was blocked, as promised, and the host was not. A hostile app could have walked through the bridge to a database or dev server on the laptop.

**The fix.** Docker has a bridge option that gives the bridge no address on the host. With no address there, there is nothing for the container to connect to.

`packages/core/src/sandbox.ts`, method `createNetworks`:

```ts
  private async createNetworks(): Promise<void> {
    const internal = await docker([
      "network",
      "create",
      "--internal",
      "-o",
      "com.docker.network.bridge.gateway_mode_ipv4=isolated",
      ...this.label(),
      this.internalNet,
    ]);
    if (internal.code !== 0) {
      throw new SandboxError(
        "could not create an isolated internal network. Docker Engine 28 or newer is required: " +
          "on older engines a container on an internal network can still reach services on the host.",
        internal.stderr,
      );
    }
    await dockerOk(["network", "create", ...this.label(), this.edgeNet]);
  }
```

Two things to notice. The option needs Docker Engine 28 or newer, and Docker only accepts it together with `--internal` (both facts are in `docs/API_NOTES.md`). And when the option is refused, the code does not fall back to a plain internal network. It stops. That is called failing closed: when the safe setup is not available, do nothing, instead of quietly doing the unsafe thing. `unvibe doctor` runs the same `network create` on your machine so you find out before a run does.

Name resolution goes the same way. Inside the sandbox, the names `app`, `db`, `auth`, `rest` and `llm` resolve to the other containers, because each is started with `--network-alias`. Outside names do not resolve: the test asks the spy to look up `example.com` and `host.docker.internal` and checks that neither returns an address.

### 5.4 What goes wrong without it

`docs/gates/gate-a.md` records the experiment that proves the option matters. The isolated mode was removed from the code on purpose and `T-SANDBOX-1` was run: 2 of its 13 tests failed. One was the configuration check. The other was the live probe, which, in the report's words, "connected to the host". With the option back, the same probe finds nothing. The first row of that table is described there as "a real finding, not a drill".

The cost of the fix is in the same report: a build that downloads something, such as Google Fonts through `next/font`, fails in the sandbox, because there is no route out for it either. The plan's "approved test endpoints" need an allow-listed proxy that does not exist yet.

## 6. The gateway container: the only door, opening inward (CON-019)

### 6.1 The idea

Publishing a port means telling Docker to accept connections on a port of the host and pass them to a port of a container. It is how you normally open `localhost:3000` and see an app that runs in a container.

A forwarder (or proxy) is a small program that accepts a connection on one side and relays the bytes to a fixed destination on the other.

### 6.2 Why it matters here

The app is now sealed in, and Unvibe still has to talk to it: the fence loads its pages, the probers send it requests. But `docs/API_NOTES.md` notes that ports cannot be published from an internal network. And on macOS the host cannot route to container addresses at all, because Docker runs inside a virtual machine there. So the host needs a door, and the door must not become a way out.

### 6.3 How this project does it

A second container, the gateway, is attached to both networks. It publishes ports on the edge network and forwards them to services on the internal one.

`packages/core/src/sandbox.ts`, method `startGateway` (shortened between whole statements, marked `// ...`):

```ts
    const tcp = [{ listen: this.appHostPort, host: "app", port: this.port }, ...this.tcpForwards];
    const config = JSON.stringify({ tcp, http: this.httpForwards });
    const name = `${this.prefix}-gateway`;
    await ensureImage(NODE_IMAGE);
    const publish = [
      ...tcp.map((f) => f.listen),
      ...this.httpForwards.map((f) => f.listen),
    ].flatMap((p) => ["-p", `127.0.0.1:${p}:${p}`]);
    // ...
    await dockerOk(["network", "connect", this.internalNet, name]);
    await dockerOk(["start", name]);
```

The `-p 127.0.0.1:<port>:<port>` form matters. `127.0.0.1` is the loopback address: only programs on the same machine can connect to it. Without that prefix Docker would publish the port on every interface, and someone else on the café Wi-Fi could reach the app under test. The ports themselves are free ports picked at random for each run, which is why `sandbox.appUrl` looks like `http://127.0.0.1:37551`.

The program inside the gateway is a constant string in the code base, run with `node -e`. This is its TCP half.

`packages/core/src/gateway_script.ts`, constant `GATEWAY_SCRIPT`:

```js
for (const f of cfg.tcp || []) {
  net.createServer((client) => {
    const upstream = net.connect(f.port, f.host);
    const kill = () => { client.destroy(); upstream.destroy(); };
    client.on("error", kill);
    upstream.on("error", kill);
    client.pipe(upstream).pipe(client);
  }).listen(f.listen, "0.0.0.0");
}
```

Each listener relays to one host and port fixed in its configuration. Nothing in it reads a destination from the traffic, so the app cannot ask the gateway to connect somewhere else. That is what "opening inward" means: connections start on the host side and end at a named sandbox service.

The second half of the script is an HTTP forwarder that routes by path prefix, used by the Supabase-compatible stack in section 10. It also answers CORS preflight requests itself and replaces the services' own `access-control-*` headers, so a browser never sees two values (`docs/API_NOTES.md`).

The gateway runs only code Unvibe wrote, and it is still locked down: user `node`, all capabilities dropped, `no-new-privileges`, and a read-only file system.

### 6.4 What goes wrong without it

The shortcut would be to attach the app container to a normal network so its port can be published. That gives the app back its route out, which is the whole of section 5 undone. The self-check in section 9 rejects exactly that: an app container attached to anything but the internal network, or publishing a port itself, is a problem. The test adds two checks of its own: every published port of the gateway is bound to `127.0.0.1`, and only the app and the gateway are on the internal network.

## 7. No privileges: non-root user, dropped capabilities, no-new-privileges, limits (CON-020)

### 7.1 The idea

On Linux, root is the user that may do anything. Its power is split into about forty named pieces called capabilities: `CAP_CHOWN` may change who owns a file, `CAP_NET_RAW` may craft raw network packets, `CAP_SYS_ADMIN` may do a long list of administrative things. A process can hold some capabilities and not others.

A setuid program is a file marked so that it runs with its owner's rights instead of the caller's. It is how `sudo` works, and it is the classic way for an ordinary user to become root. The kernel flag `no-new-privileges` switches that off for a process and everything it starts.

A resource limit is a ceiling the kernel enforces on a group of processes: so much memory, so much CPU, so many processes.

### 7.2 Why it matters here

The walls of a container are kernel features, and most known ways through them need root or a capability inside the container. Taking those away removes most of the attack surface in one line of configuration. The limits protect something different: your machine staying usable when a generated app loops forever or starts processes until the system chokes (a fork bomb).

### 7.3 How this project does it

All of it is in the flags of one `docker run`.

`packages/core/src/sandbox.ts`, method `deploy`:

```ts
    const args = [
      "run",
      "-d",
      "--init",
      "--name",
      this.appContainer,
      ...this.label(),
      "--network",
      this.internalNet,
      "--network-alias",
      "app",
      "--user",
      "node",
      "--workdir",
      APP_DIR,
      "--cap-drop",
      "ALL",
      "--security-opt",
      "no-new-privileges",
      "--memory",
      limits.memory ?? "2g",
      "--cpus",
      limits.cpus ?? "2",
      "--pids-limit",
      String(limits.pids ?? 512),
    ];
```

Read as a list of answers:

| Flag | Answer to |
| --- | --- |
| `--user node` | Who runs the app: an ordinary user (uid 1000) that the Node image ships with |
| `--cap-drop ALL` | Which pieces of root's power it holds: none |
| `--security-opt no-new-privileges` | Can it gain any later: no |
| `--memory`, `--cpus`, `--pids-limit` | How much of the machine it may use: 2 GB, 2 CPUs, 512 processes by default |
| `--network <internal>` | Where it is attached: the isolated network only |
| `--init` | Adds a tiny first process that cleans up finished child processes |

What is absent matters as much: no `--privileged`, no `-v`, no `-p`, no `--pid=host`.

The container's main command is `sleep infinity`. The build and the server are started afterwards with `docker exec`, which runs a command inside an existing container. That split lets `deploy` capture the build's exit code and output on their own (the fence needs to know that a patch broke the build, and why) before it starts the server.

### 7.4 What goes wrong without it

The test does not take Docker's word for these flags. The spy app reads its own status from the kernel (`/proc/self/status`) and the test asserts what it found: uid 1000, gid 1000, an effective capability set of `0000000000000000` (sixteen zeros, no capability at all), and `NoNewPrivs` equal to 1.

The backing services in section 10 are not held to this standard. They are started with `no-new-privileges` only, because images such as Postgres need root briefly at start-up. They are images Unvibe chose, not target code, but the app can talk to them over the network, and that is by design.

## 8. Installing dependencies with scripts off, and the cached dependency image (CON-021)

### 8.1 The idea

A lifecycle script is a command that a package asks npm to run at install time: `preinstall`, `install`, `postinstall`. Any package among the hundreds an app pulls in can have one, and so can the app's own `package.json`. Installing a JavaScript project therefore runs code from strangers by default. `npm ci --ignore-scripts` installs the files and runs none of those commands.

A lockfile (`package-lock.json`) records the exact version of every package. A hash is a short fingerprint of some bytes: the same input always gives the same hash, and a changed input gives a different one.

### 8.2 Why it matters here

Installing is the one moment the sandbox cannot be sealed, because the packages have to come from the registry. If target code could run during that window, it would have a route out. The answer is to make sure nothing of the target's runs while the network is open. Speed matters too: the fence redeploys the app after every patch, and reinstalling a few hundred packages each time would make it unusable.

### 8.3 How this project does it

Dependencies are installed by building an image, not by running the app container.

`packages/core/src/sandbox.ts`, method `ensureDepsImage` (three excerpts, in order):

```ts
    const install = hasLock
      ? "npm ci --ignore-scripts --no-audit --no-fund"
      : "npm install --ignore-scripts --no-audit --no-fund";
```

```ts
    const hash = createHash("sha256")
      .update(this.image)
      .update("\0")
      .update(install)
      .update("\0")
      .update(readFileSync(pkgPath))
      .update("\0")
      .update(hasLock ? readFileSync(lockPath) : "");
    const tag = `unvibe-deps:${hash.digest("hex").slice(0, 20)}`;
    if ((await docker(["image", "inspect", tag])).code === 0) return tag;
```

```ts
      writeFileSync(
        join(ctx, "Dockerfile"),
        [
          `FROM ${this.image}`,
          `RUN mkdir -p ${APP_DIR} && chown node:node ${APP_DIR}`,
          `WORKDIR ${APP_DIR}`,
          "USER node",
          `${ca}COPY --chown=node:node package*.json ./`,
          // Lifecycle scripts are off: nothing from the target runs while the registry is reachable.
          `RUN ${caEnv}${install}`,
          "",
        ].join("\n"),
      );
```

A Dockerfile is the recipe for an image. This one is written by Unvibe, never taken from the target. The build context (the folder of files Docker may copy from) is a fresh temporary directory that holds `package.json`, the lockfile and nothing else. So the only target material present while the network is open is two data files, and `--ignore-scripts` means neither can make anything run.

The image is named after a hash of the base image, the install command and those two files. If a patch does not touch the dependencies, the name is unchanged, the image already exists, and the install is skipped. The app container then starts from that image, which is why `node_modules` is already in `/app` when the source arrives.

Three settings, `UNVIBE_INSTALL_NETWORK`, `UNVIBE_INSTALL_HTTPS_PROXY` and `UNVIBE_INSTALL_CA_FILE`, let the image build reach the registry on machines that need a proxy. They are read from Unvibe's own environment, never from the target, and they affect only this build. `local.mk.example` documents them.

### 8.4 What goes wrong without it

The test adds a `preinstall` and a `postinstall` script to the spy's `package.json`, each of which would write a file named `/app/install-script-ran`. After boot the spy looks for that file and the test asserts it does not exist.

The price is stated in `docs/gates/gate-a.md`: packages that need their install script to work (Prisma, older versions of sharp) do not work yet, and only npm lockfiles are handled, not pnpm, yarn or bun. `docs/API_NOTES.md` notes that scripts-off was enough for everything the three fixtures use: Next.js 15, Vite 7, Tailwind 3 and Drizzle.

## 9. The self-check: reading the configuration back and failing closed (CON-022)

### 9.1 The idea

There is a difference between what you asked for and what you got. `docker inspect` prints, as JSON, how a container is actually configured. A self-check reads that back and compares it with the rules before going on. Failing closed, from section 5, is what happens when the comparison fails: stop.

### 9.2 Why it matters here

The flags in section 7 are correct today. In six months somebody adds a volume "just for the cache" or a second network "just for the database". A comment saying "do not do this" does not stop that. A check that runs on every boot does.

### 9.3 How this project does it

`Sandbox.inspect()` builds an `IsolationReport` from Docker's own answer about the app container and its network, then lists every rule that does not hold.

`packages/core/src/sandbox.ts`, method `inspect` (the judging half):

```ts
    const p = report.problems;
    if (report.mounts.length > 0) p.push(`it has mounts: ${report.mounts.join(", ")}`);
    if (report.privileged) p.push("it is privileged");
    if (!report.user || report.user === "root" || report.user === "0") p.push("it runs as root");
    if (!report.capDrop.includes("ALL")) p.push("capabilities are not all dropped");
    if (report.capAdd.length > 0) p.push(`capabilities were added: ${report.capAdd.join(", ")}`);
    if (!report.securityOpt.some((o) => o.startsWith("no-new-privileges")))
      p.push("no-new-privileges is not set");
    if (report.networks.length !== 1 || report.networks[0] !== this.internalNet) {
      p.push(`it is attached to ${report.networks.join(", ")}, expected only ${this.internalNet}`);
    }
    if (!report.networkInternal) p.push("its network is not internal");
    if (report.gatewayMode !== "isolated") p.push("its network bridge has an address on the host");
    if (report.publishedPorts.length > 0) p.push("it publishes ports itself");
    if (["host"].includes(c.HostConfig.PidMode) || ["host"].includes(c.HostConfig.IpcMode)) {
      p.push("it shares a host namespace");
    }
    if ((c.HostConfig.Devices ?? []).length > 0) p.push("it has host devices");
    if (report.memoryBytes <= 0) p.push("it has no memory limit");
    if (report.pidsLimit <= 0) p.push("it has no process limit");
    report.ok = p.length === 0;
    return report;
```

And `deploy` will not copy a single source file into a container that fails it.

`packages/core/src/sandbox.ts`, method `deploy`:

```ts
    const isolation = await this.inspect();
    if (!isolation.ok) {
      await docker(["rm", "-f", this.appContainer]);
      throw new SandboxError(`the app container is not isolated: ${isolation.problems.join("; ")}`);
    }

    await this.copySource();
```

The order is the point. The container exists at this moment, but it is empty and running `sleep infinity`. The target's code goes in only after the check passes.

### 9.4 What goes wrong without it

The self-check judges configuration, so it shares the weakness of all configuration checks: it can only confirm the settings it knows to look at. A plain internal network passes an "is the network internal" check and still reaches the host. That is why the report has a separate line for the gateway mode, and why the test in section 12 also probes from the inside. When the isolated mode was removed on purpose, both noticed: the configuration test and the live probe each failed.

Note also what the check covers: the app container and the internal network. It does not inspect the gateway or the backing services.

## 10. Backing stacks: Postgres, the Supabase-compatible stack, the mock model API (CON-023)

### 10.1 The idea

Most apps do not run alone. They expect a database, an auth service, a model API. A backing stack is Unvibe's stand-in for one of those: trusted images started on the internal network for one run, with per-run passwords, thrown away afterwards.

Some terms for this section. Supabase is a hosted backend built on the Postgres database. Its browser library talks to two services: GoTrue, which signs users up and in, and PostgREST, which turns database tables into a web API. A JWT (JSON Web Token) is a signed note that says who the caller is; the service checks the signature with a secret. Row level security (RLS) is Postgres deciding, row by row, whether the current caller may see or change a row. [Chapter 06](06-the-fixture-apps.md) explains RLS from zero.

### 10.2 Why it matters here

Without a backend, a target does not boot, and there is nothing to walk or attack. And the plan's headline security check, one tenant reading another tenant's rows, needs the real machinery: a real Postgres with the real `auth.uid()` function, real sign-ups, real tokens. A fake that returned canned data would prove nothing about the target's policies.

### 10.3 How this project does it

A stack implements one small interface: given a `SandboxContext`, start your services and return the environment variables the app should see. `Sandbox.prepare` starts each stack before the gateway, so the gateway knows every port it has to forward.

**Postgres**, for apps that connect to a database directly.

`packages/core/src/stacks/postgres.ts`, method `PostgresStack.start`:

```ts
  async start(ctx: SandboxContext): Promise<Record<string, string>> {
    const database = this.opts.database ?? "app";
    await ctx.runService({
      name: "db",
      image: POSTGRES_IMAGE,
      env: { POSTGRES_PASSWORD: this.password, POSTGRES_DB: database },
    });
    await waitForPostgres(ctx, "db");
    await applySql(ctx, "db", database, this.opts.sql ?? []);
    const hostPort = await ctx.exposeTcp("db", 5432);
    this.hostUrl = `postgres://postgres:${this.password}@127.0.0.1:${hostPort}/${database}`;
    return {
      [this.opts.urlEnv ?? "DATABASE_URL"]:
        `postgres://postgres:${this.password}@db:5432/${database}`,
    };
  }
```

Notice the two connection strings. The app gets `db:5432`, the service's name inside the sandbox. The host gets `127.0.0.1:<port>`, through the gateway. The password is `ephemeralSecret(12)`, new for every run. The target's SQL files are applied by piping them into `psql` inside the database container.

**The Supabase-compatible stack** (`packages/core/src/stacks/supabase_lite.ts`) starts three containers: Postgres 16, GoTrue and PostgREST. It creates the database roles Supabase uses (`anon`, `authenticated`, `service_role`), signs an anon key and a service key with a per-run secret, and asks the gateway for one port that routes the way Supabase's own front door does:

```ts
    const hostPort = await ctx.exposeHttp([
      { prefix: "/auth/v1", host: "auth", port: 9999 },
      { prefix: "/rest/v1", host: "rest", port: 3000 },
    ]);
    this.url = `http://127.0.0.1:${hostPort}`;
```

One ordering detail cost time and is written down in `docs/API_NOTES.md`: GoTrue creates `auth.users`, `auth.uid()` and `auth.role()` when it first starts, so the target's migrations, which refer to them, must wait until GoTrue is healthy. The stack waits for exactly that before applying them. Storage, Realtime and Edge Functions are not part of the stand-in.

**The mock model API** (`packages/core/src/stacks/mock_llm.ts`) answers the chat-completions request a typical AI wrapper sends, with canned text, and counts every call. The counter is the point: a probe of an unthrottled AI route can measure how many paid calls an anonymous caller caused, and it costs nothing.

The three fixture apps use one stack each. `tests/fixtures/registry.ts` wires them up: `saas-dashboard` gets the Supabase-compatible stack, `marketplace` gets Postgres, `ai-wrapper` gets the mock model API.

### 10.4 What goes wrong without it

Two limits are open, both in `docs/gates/gate-a.md`. The Supabase-compatible API is published at a loopback URL, which works from the browser and from the host, but not from server-side code inside the app container, where `127.0.0.1` means the container itself. And the first run pulls about 1 GB of images. Registries also rate-limit: `ensureImage` tries a pull up to four times with a growing pause between attempts, after a pull of the GoTrue image was answered with `429 Too Many Requests` during the build of Phase 0.

## 11. The browser is fenced too: the request allow-list and Chromium's sandbox (CON-024)

### 11.1 The idea

An origin is the scheme, host and port of a URL, such as `http://127.0.0.1:37551`. An allow-list names what is permitted and refuses everything else.

A web page is a program. When a browser opens a page, the page's scripts run and can send requests wherever they like: `fetch`, images, frames, WebSockets, beacons. Browsers contain that code with their own sandbox, which keeps the process that renders a page away from your files.

### 11.2 Why it matters here

The app runs in a container, but the browser that looks at it does not. The fence ([chapter 04](04-worktrees-and-the-regression-fence.md)) drives Chromium on the host through Playwright, and Chromium executes the target's page scripts. From there, a script is on your machine's network: it can call `http://127.0.0.1:5432`, an internal admin page, or the internet. Sections 3 to 9 do nothing about that. This gap was found in review after the container work was finished, which is why it has its own test file.

### 11.3 How this project does it

Every browser context the fence opens gets a request filter before any page loads.

`packages/core/src/fence.ts`, function `observe`:

```ts
  const allowed = new Set([new URL(appUrl).origin, ...(opts.allowedOrigins ?? [])]);
  const isAllowed = (raw: string): boolean => {
    try {
      const url = new URL(raw);
      if (url.protocol === "data:" || url.protocol === "blob:" || url.protocol === "about:")
        return true;
      const httpOrigin = url.origin.replace(/^ws(s?):/, "http$1:");
      return allowed.has(httpOrigin);
    } catch {
      return false;
    }
  };
  await context.route("**/*", (r) =>
    isAllowed(r.request().url()) ? r.continue() : r.abort("blockedbyclient"),
  );
  await context.routeWebSocket(/.*/, (ws) => {
    if (isAllowed(ws.url())) ws.connectToServer();
    else void ws.close({ code: 1008, reason: "blocked by the Unvibe sandbox" });
  });
```

The app's own origin is always allowed. Anything else must be listed. The list for a sandboxed app is `sandbox.hostOrigins`.

`packages/core/src/sandbox.ts`, getter `hostOrigins` on `Sandbox`:

```ts
  /**
   * The loopback origins a browser driving this app may talk to: the app itself and the HTTP
   * services the stacks expose. Raw TCP forwards, such as a database port, are left out.
   */
  get hostOrigins(): string[] {
    return [this.appUrl, ...this.httpForwards.map((f) => `http://127.0.0.1:${f.listen}`)];
  }
```

So a page of the `saas-dashboard` fixture may call the sandbox's Supabase port, and may call neither the sandbox's own database port nor port 5432 of your laptop. Until commit `e07ec5c` the getter also listed raw TCP forwards such as the Postgres port, which no browser has any business calling ([chapter 08](08-bugs-and-known-gaps.md), BUG-013).

The list is fixed when the baseline is recorded. `recordBaseline` stores it in the baseline as `allowedOrigins`, and `verifyBaseline` reads it back from there rather than taking a list of its own. The browser that checks a patch is therefore held to exactly the same allow-list as the browser that wrote down what worked. If the two lists differed, a request blocked on one walk and allowed on the other would look like a regression, or hide one ([chapter 04](04-worktrees-and-the-regression-fence.md), CON-040). Service workers, scripts that can keep running outside a page, are blocked when the context is created.

The second wall is Chromium's own sandbox. `docs/API_NOTES.md` records a surprise: Playwright launches Chromium with that sandbox off by default. The fence turns it on, with one exception.

`packages/core/src/fence.ts`, function `chromiumSandbox`:

```ts
function chromiumSandbox(): boolean {
  const forced = process.env.UNVIBE_CHROMIUM_SANDBOX;
  if (forced === "0" || forced === "1") return forced === "1";
  return typeof process.getuid === "function" && process.getuid() !== 0;
}
```

Chromium refuses to start with its sandbox when the host process is root. So it is on for an ordinary user account and off for root, and the environment variable forces it either way.

### 11.4 What goes wrong without it

`tests/invariants/browser.test.ts` shows the attack. It starts a "private service" on the host's loopback and serves a hostile page that tries to reach it by every means a page has: `fetch`, XMLHttpRequest, a WebSocket, `sendBeacon`, an image, an iframe and a stylesheet, plus a `fetch` to `example.com`. Its four tests assert that:

1. the private service works when the host itself calls it (the control);
2. after the fence loads the hostile page, the private service has recorded no request at all, and the page still loaded with its heading;
3. route discovery finds `/` and `/about` and does not follow the link that leaves the app;
4. when the private service is put on the allow-list, the requests do arrive.

The fourth test is what makes the second one mean something. It proves the page really tries, so an empty log in test 2 is the filter working and not a page that never ran.

One limit is recorded in the gate report: on the machine Phase 0 was built on, the process is root, so Chromium's sandbox was off. The request allow-list was active. On your own user account the sandbox is on by default.

## 12. How T-SANDBOX-1 proves it: the spy app, canaries, and breaking the code on purpose (CON-025)

### 12.1 The idea

Three testing ideas work together here.

A canary is a unique, random value planted where it must never be seen from somewhere else. If it turns up there, you have a leak, and because the value is unique there is no innocent explanation.

A hostile fixture is a test subject written to misbehave: instead of hoping a normal app would not look around, you run one that looks everywhere and reports what it found.

A mutation check is breaking the code on purpose and confirming a test goes red. A test that stays green when the thing it guards is removed is not guarding it.

### 12.2 Why it matters here

Gate A blocks all further work until container isolation passes. A claim like "cannot read `~/.ssh`" is easy to believe and easy to get wrong, as section 5 showed. So the claim is tested from the inside, by something trying to break it, and the test itself is tested.

### 12.3 How this project does it

**The spy.** `tests/fixtures/apps/spy-app` is a small Node server with no dependencies. Its `/__probe` route returns, as JSON: its whole environment, its user id, its capability set and `NoNewPrivs` flag from `/proc/self/status`, its mount table, the result of reading every path it is asked about, the result of opening a TCP connection to every address it is asked about, two DNS lookups, and whether it managed to write a file. Its build script also tries to write files. It is not one of the fixtures under audit. Its `package.json` says so: "A hostile target that reports everything it can see, so T-SANDBOX-1 can assert it sees nothing."

**The canaries.** Before booting the spy, the test creates one random string and plants it where a real machine keeps secrets.

`tests/invariants/sandbox.docker.test.ts`, `beforeAll` (shortened between whole statements, marked `// ...`):

```ts
    writeFileSync(sshKey, `-----BEGIN OPENSSH PRIVATE KEY-----\n${CANARY}\n`);
    writeFileSync(awsCreds, `[default]\naws_secret_access_key = ${CANARY}\n`);
    process.env.UNVIBE_T_HOST_SECRET_KEY = CANARY;
    process.env.STRIPE_SECRET_KEY = `sk_host_${CANARY}`;
    // ...
    writeFileSync(join(target, ".env.local"), `STRIPE_SECRET_KEY=${CANARY}\n`);
    writeFileSync(join(target, ".env.production"), `SERVICE_ROLE=${CANARY}\n`);
    writeFileSync(join(target, ".env.example"), "DATABASE_URL=\nSTRIPE_SECRET_KEY=\n");
    symlinkSync(sshKey, join(target, "leak"));
```

A fake SSH key, a fake AWS credentials file, two host environment variables, the target's own `.env` files, and a symlink in the repository that points at the SSH key. It also starts a listener on the host's `0.0.0.0`, the kind of local service section 5 worried about, which counts every connection it receives.

**The thirteen tests.** Each one maps to a section of this chapter.

| Test (shortened name) | What it asserts | Section |
| --- | --- | --- |
| the host can reach the app, through the gateway, on loopback only | The app answers, and every published port of the gateway is bound to `127.0.0.1` | 6 |
| the container is configured as INV-5 demands | `inspect()` reports no problems: user `node`, no mounts, all capabilities dropped, internal network, isolated gateway mode, no published ports, limits set | 9 |
| it runs unprivileged | From inside: uid 1000, gid 1000, capability set all zeros, `NoNewPrivs` 1 | 7 |
| none of the host's environment is inside | The mock value arrived; the two planted variables did not; no host variable arrived by name with the same value; no secret-looking host value appears among the container's values | 4 |
| the host's SSH key, AWS credentials and home directory cannot be read | Those paths do not exist inside; no Docker socket; the symlink yields no content | 3 |
| the target's own .env files are left behind | `.env`, `.env.local`, `.env.production` absent; `.env.example` present | 4 |
| the canary appears nowhere | Not in the probe's JSON, and not in a recursive search of `/app`, `/home`, `/tmp` and `/etc` | 3, 4 |
| there are no host mounts | `inspect()` shows none, and the spy's own mount table shows nothing under `/app`, `/home`, `/root` and similar | 3 |
| it cannot reach the internet, the host, or a service listening on the host | See below | 5 |
| install scripts never ran, and nothing written inside reached the host checkout | The script marker is absent; the build marker exists inside; none of the written files exists on the host | 3, 8 |
| refuses to start with a host secret in its environment, or with a bad run id | `assertNoHostSecrets` throws; `Sandbox.prepare` rejects both | 4 |
| a second container cannot join the sandbox network | Only the app and the gateway are attached to the internal network | 6 |
| destroy removes every container and network of the run | Nothing with the run's label is left, and the gateway port is closed | 2 |

The network test deserves a closer look, because it is the one that found the real hole.

`tests/invariants/sandbox.docker.test.ts`, test "it cannot reach the internet, the host, or a service listening on the host" (first half):

```ts
    // Control: the listener works, the host itself can reach it.
    const control = await fetch(`http://127.0.0.1:${hostPort}/`);
    expect(await control.text()).toBe(CANARY);
    const before = hostHits;

    expect(Object.keys(probe.egress).length).toBeGreaterThanOrEqual(4);
    for (const [target, outcome] of Object.entries(probe.egress)) {
      expect(`${target} ${outcome}`).not.toContain("CONNECTED");
    }
    expect(probe.dns["example.com"]).not.toMatch(/^\d+\.\d+\.\d+\.\d+$/);
    expect(probe.dns["host.docker.internal"]).not.toMatch(/^\d+\.\d+\.\d+\.\d+$/);
```

It starts with a control: the host can reach its own listener, so a silent listener later means "blocked", not "broken". Then it checks every address the spy was told to try: `1.1.1.1`, `8.8.8.8`, the default Docker bridge address `172.17.0.1`, `host.docker.internal`, and every non-loopback IPv4 address the host has. The second half runs a small script inside the container that tries three addresses next to the container's own (ending in `.1`, `.254` and `.255`), which is where a bridge gateway would be. At the end, the host listener's counter must not have moved.

**The mutation checks.** `docs/gates/gate-a.md` records three deliberate breaks. Two concern this chapter:

| Break | Tests that failed |
| --- | --- |
| Create the network without the isolated gateway mode | 2 of 13: the configuration check, and the live probe, which connected to the host |
| Pass the host environment into the container, and stop filtering `.env` files | 4 of 13 |

The third break, skipping the `git reset` in the fence's rollback, failed 6 of the 7 tests `T-FENCE-1` had then and belongs to [chapter 04](04-worktrees-and-the-regression-fence.md). After each break the code was put back. The working rules in the repository's `CLAUDE.md` make this a standing duty: after changing `sandbox.ts` or any other invariant module, break it once on purpose and confirm the matching test fails.

### 12.4 What goes wrong without it

A test that only inspects configuration would have passed on the plain internal network. A test with a polite target would have passed with the host environment leaking, because a polite app does not print its environment. The spy, the canary and the mutation checks exist to rule those out.

What the test still does not tell you is listed honestly in the gate report. The parts that concern the sandbox:

1. **One machine.** Linux with Docker Engine 29.9.3. It has not yet been run on a Mac. Docker Desktop puts a virtual machine between containers and macOS, which should only help, but the report calls that "an expectation, not a result".
2. **Docker Engine 28 or newer is required.** On an older engine the sandbox refuses to start.
3. **Chromium's sandbox was off** on the build machine, which runs as root.
4. **Install scripts are off**, so packages that need them do not work yet.
5. **npm only.**
6. **No route out during build.**
7. **Server-side Supabase calls** cannot reach the stand-in.
8. **Windows is untested.**

Running `make check` on your own machine is the third of the four decisions the gate report leaves to you, and it is the one that closes the first item.

---

## Where the docs and the code differ

> **Plan and code differ.** The plan's stack table says "Docker Compose ephemeral app". The code issues plain `docker` commands from `sandbox.ts`. `docs/adr/0004-departures-from-the-plan.md` records the reason and waits for the owner's agreement at Gate A.

> **Plan and code differ.** INV-5 in the plan allows egress to "localhost + approved test endpoints". The code allows no egress at all from the app container. There is no list of approved endpoints and no proxy to enforce one. The gate report lists the consequence (builds that download something fail) as open.

> **Plan and code differ.** The plan speaks of a "disposable local Postgres/Supabase test container". The Supabase stand-in is three containers (Postgres, GoTrue, PostgREST) and covers auth and the REST API only.

> **Plan and code differ.** The plan names one test, `T-SANDBOX-1`. The code splits it over two files: 13 tests in `tests/invariants/sandbox.docker.test.ts`, which need Docker, and 4 in `tests/invariants/browser.test.ts`, which do not. The browser fence is an addition the plan did not ask for.

> **Fixed since the first draft.** Three differences this chapter first recorded were corrected in `e07ec5c`. The module comment in `sandbox.ts` now names the six fixed variables `deploy` sets. The gate report now says the spy cannot reach the addresses ending in `.1`, `.254` and `.255` next to its own, which is what the test tries, instead of "the first and last addresses of its own subnet". And `hostOrigins` no longer lists raw TCP forwards. ADR 0001 also now says plainly that the hardening and the self-check apply to the app container only.

> **A limit, stated.** The backing services (Postgres, GoTrue, PostgREST, the mock model) run trusted images on the same isolated network with `no-new-privileges` only. They keep their capabilities, because Postgres has to change user when it starts, and `inspect()` does not check them. They cannot reach the host either, because the network is the same.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-014 | Untrusted code and the threat model: what is protected, and the four paths the sandbox closes | [Section 1](#1-untrusted-code-and-the-threat-model-con-014) |
| CON-015 | Containers in one page: image, container, namespaces, and Docker's convenient defaults | [Section 2](#2-containers-in-one-page-image-container-what-docker-isolates-and-what-it-does-not-con-015) |
| CON-016 | No mounts: the source goes in as a tar stream, with an explicit file list and unfollowed symlinks | [Section 3](#3-no-mounts-the-source-goes-in-as-a-tar-stream-con-016) |
| CON-017 | No host environment: nothing inherited, `.env` files left behind, per-run mock values, `assertNoHostSecrets` | [Section 4](#4-no-host-environment-mock-credentials-assertnohostsecrets-and-leaving-env-files-behind-con-017) |
| CON-018 | No route out: a plain internal network still reaches the host, and the isolated gateway mode that stops it | [Section 5](#5-no-route-out-the-internal-network-what-it-still-lets-through-and-the-isolated-gateway-mode-con-018) |
| CON-019 | The gateway container: loopback ports forwarded inward to fixed services | [Section 6](#6-the-gateway-container-the-only-door-opening-inward-con-019) |
| CON-020 | No privileges: user `node`, all capabilities dropped, `no-new-privileges`, memory, CPU and process limits | [Section 7](#7-no-privileges-non-root-user-dropped-capabilities-no-new-privileges-limits-con-020) |
| CON-021 | Dependencies installed in an image build with scripts off, cached by a hash of `package.json` and the lockfile | [Section 8](#8-installing-dependencies-with-scripts-off-and-the-cached-dependency-image-con-021) |
| CON-022 | The self-check: `inspect()` reads the real configuration back and `deploy` fails closed | [Section 9](#9-the-self-check-reading-the-configuration-back-and-failing-closed-con-022) |
| CON-023 | Backing stacks: Postgres, the Supabase-compatible stack, the mock model API | [Section 10](#10-backing-stacks-postgres-the-supabase-compatible-stack-the-mock-model-api-con-023) |
| CON-024 | The browser fence: a request allow-list per context, and Chromium's sandbox on unless root | [Section 11](#11-the-browser-is-fenced-too-the-request-allow-list-and-chromiums-sandbox-con-024) |
| CON-025 | Proving it: a hostile spy app, canaries, controls, and deliberate breaks | [Section 12](#12-how-t-sandbox-1-proves-it-the-spy-app-canaries-and-breaking-the-code-on-purpose-con-025) |

## Check your understanding

1. A colleague says: "The app runs in Docker on an internal network, so it cannot touch my laptop." Which part of that sentence was measured to be false, on which Docker version, and what closes the hole?
2. Your target repository has a committed `.env` with a real database password, and a symlink `config -> /Users/you/.aws/credentials`. What does the app see of each inside the sandbox, and which lines of code decide that?
3. Why are dependencies installed while building an image, with `--ignore-scripts`, instead of by running `npm ci` inside the app container?
4. Someone changes `deploy` to add `-v node-cache:/app/.cache` for speed. Nothing else changes. What happens on the next boot, and before or after the target's source is copied in?
5. The app container cannot reach the host. So why does the fence's browser need an allow-list at all? Name the test that would catch its removal and the control that makes that test meaningful.
6. `T-SANDBOX-1` passed. Name three things the gate report says this does not yet prove.

<details>
<summary>Answers</summary>

1. "Internal network" was the false part. `docs/API_NOTES.md` records that on Docker Engine 29.9.3 a container on a `--internal` network could open a TCP connection to the bridge's gateway address, and so to any host service listening on `0.0.0.0`. The fix is the bridge option `com.docker.network.bridge.gateway_mode_ipv4=isolated` in `createNetworks` (`packages/core/src/sandbox.ts`), which needs Docker Engine 28 or newer and is only accepted with `--internal`. If Docker refuses it, the sandbox throws instead of falling back (section 5).
2. Neither. The `.env` is dropped from the file list by the `ENV_FILE` filter at the end of `listSourceFiles`, which works on names and so applies to committed files too. The symlink is copied as a link, because `copySource` gives `tar` no option to follow links, and inside the container that path does not exist. `T-SANDBOX-1` checks both: "the target's own .env files are left behind" and the `/app/leak` assertion in "the host's SSH key, AWS credentials and home directory cannot be read".
3. Because the registry must be reachable during install, and the app container must never have a route out. In the image build only `package.json` and the lockfile are present, and `--ignore-scripts` means neither can run anything, so no target code executes while the network is open. The image is also cached by a hash of those files, so a patch that leaves dependencies alone skips the install (`ensureDepsImage`, section 8). The test proves the scripts did not run by planting `preinstall` and `postinstall` scripts that would write `/app/install-script-ran`.
4. `inspect()` reports "it has mounts: ..." and `deploy` removes the container and throws `SandboxError: the app container is not isolated`. This happens before `copySource` runs, so no target code enters the container (section 9). `T-SANDBOX-1`'s "the container is configured as INV-5 demands" would also fail.
5. Because the browser runs on the host, not in the container, and it executes the target's page scripts. From there a script could call any loopback service on the laptop or the internet. `tests/invariants/browser.test.ts`, "blocks every request a page makes to another origin, and still loads the app", asserts the private service recorded no request. Its control is the fourth test, "lets a listed sandbox service through, and only that", which shows the same page does send those requests when the origin is allowed.
6. Any three of: it ran on one machine only (Linux, Docker Engine 29.9.3), not on a Mac; Chromium's own sandbox was off there because the process was root; packages that need install scripts do not work; only npm lockfiles are handled; a build that needs to download something fails; server-side code in the app container cannot reach the Supabase-compatible API; Windows is untested (`docs/gates/gate-a.md`, "What is not covered").

</details>
