/** Review-group classification shared by the sibling extensions. Imports nothing: no node_modules here. */

type GroupName =
  | "Contracts"
  | "Code"
  | "Styles"
  | "Tests"
  | "Docs"
  | "Config"
  | "Index"
  | "Migrations"
  | "Generated";

interface Matcher {
  directories?: string[];
  basenames?: RegExp[];
  extensions?: string[];
  /** Match only when both the directory and the extension match. */
  directoryAndExtension?: boolean;
}

// `order` is the review order. `precedence` decides a file that several rules match; Code takes the rest.
const GROUP_RULES = {
  order: [
    "Contracts",
    "Code",
    "Styles",
    "Tests",
    "Docs",
    "Config",
    "Index",
    "Migrations",
    "Generated",
  ] as readonly GroupName[],
  precedence: [
    "Generated",
    "Tests",
    "Contracts",
    "Config",
    "Docs",
    "Styles",
    "Migrations",
    "Index",
  ] as readonly GroupName[],
  matchers: {
    Generated: {
      directories: ["__snapshots__", "generated"],
      basenames: [
        /\.lock$/,
        /\.lockb$/,
        /-lock\.(json|ya?ml)$/,
        /^go\.sum$/,
        /\.min\.(js|css)$/,
      ],
      extensions: [".snap", ".map"],
    },
    Tests: {
      directories: ["tests", "__tests__", "fixtures", "fixture"],
      basenames: [
        /\.(test|spec)\.[jt]sx?$/,
        /^test_.*\.py$/,
        /_test\.py$/,
        /^conftest\.py$/,
      ],
    },
    Contracts: {
      basenames: [/^(openapi|swagger)\.(ya?ml|json)$/, /\.schema\.json$/],
      extensions: [".proto", ".graphql", ".gql", ".sql"],
    },
    Config: {
      directories: [".github", ".circleci"],
      basenames: [
        /^Dockerfile/,
        /\.dockerfile$/,
        /^docker-compose/,
        /^Makefile$/,
        /^package\.json$/,
        /^tsconfig.*\.json$/,
        /^requirements.*\.txt$/,
        /^\.(eslintrc|prettierrc|editorconfig|gitignore|env\.example)/,
      ],
      extensions: [".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf"],
    },
    Docs: {
      extensions: [".md", ".mdx", ".markdown", ".txt", ".rst", ".adoc"],
    },
    Styles: {
      extensions: [".css", ".scss", ".sass", ".less", ".styl"],
    },
    Migrations: {
      directories: ["migrations"],
      extensions: [".py"],
      directoryAndExtension: true,
    },
    Index: {
      basenames: [/^index\.tsx?$/, /^__init__\.py$/],
    },
  } as Partial<Record<GroupName, Matcher>>,
};

export interface DirectoryRun<T extends { path: string }> {
  /** Parent directory without a trailing slash; "" for the repo root. */
  directory: string;
  files: T[];
}

export interface Group<T extends { path: string }> {
  name: GroupName;
  files: T[];
  directories: DirectoryRun<T>[];
}

function splitPath(path: string): { directories: string[]; basename: string } {
  const segments = path.split("/");
  const basename = segments[segments.length - 1];
  const directories = segments.slice(0, -1);
  return { directories, basename };
}

function hasExtension(basename: string, extensions: string[]): boolean {
  const lower = basename.toLowerCase();
  return extensions.some((extension) => lower.endsWith(extension));
}

function matches(matcher: Matcher, path: string): boolean {
  const { directories, basename } = splitPath(path);
  const inDirectory = directories.some((directory) =>
    (matcher.directories ?? []).includes(directory),
  );
  const extensionMatches = hasExtension(basename, matcher.extensions ?? []);
  if (matcher.directoryAndExtension) {
    return inDirectory && extensionMatches;
  }
  if (inDirectory || extensionMatches) {
    return true;
  }
  return (matcher.basenames ?? []).some((pattern) => pattern.test(basename));
}

function groupOf(path: string): GroupName {
  for (const name of GROUP_RULES.precedence) {
    const matcher = GROUP_RULES.matchers[name];
    if (matcher && matches(matcher, path)) {
      return name;
    }
  }
  return "Code";
}

/** Directory of a path, "" for a file at the root. */
export function directoryOf(path: string): string {
  return splitPath(path).directories.join("/");
}

/** Clusters files by parent directory, directories in first-appearance order, files in input order. */
function byDirectory<T extends { path: string }>(
  files: readonly T[],
): DirectoryRun<T>[] {
  const runs = new Map<string, T[]>();
  for (const file of files) {
    const directory = directoryOf(file.path);
    const members = runs.get(directory) ?? [];
    members.push(file);
    runs.set(directory, members);
  }
  return [...runs].map(([directory, members]) => ({
    directory,
    files: members,
  }));
}

/** Non-empty groups in rule order; inside a group, files cluster by directory (see byDirectory). */
export function buildGroups<T extends { path: string }>(
  files: readonly T[],
): Group<T>[] {
  const byName = new Map<GroupName, T[]>();
  for (const file of files) {
    const name = groupOf(file.path);
    const members = byName.get(name) ?? [];
    members.push(file);
    byName.set(name, members);
  }
  const groups: Group<T>[] = [];
  for (const name of GROUP_RULES.order) {
    const members = byName.get(name);
    if (!members) continue;
    const directories = byDirectory(members);
    const files = directories.flatMap((run) => run.files);
    groups.push({ name, files, directories });
  }
  return groups;
}

/** The files in the order the sidebar lists them. */
export function groupedOrder<T extends { path: string }>(
  files: readonly T[],
): T[] {
  return buildGroups(files).flatMap((group) => group.files);
}
