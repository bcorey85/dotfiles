/** Code / Tests / Index / Migrations classification shared by the sibling extensions. Imports nothing: no node_modules here. */

type GroupName = "Code" | "Tests" | "Index" | "Migrations";

// Precedence: Tests (incl. fixtures dirs), then Migrations, then Index; else Code.
const GROUP_RULES = {
  order: ["Code", "Tests", "Index", "Migrations"] as readonly GroupName[],
  testDirectories: ["tests", "__tests__"],
  fixtureDirectories: ["fixtures", "fixture"],
  testBasenames: [/\.(test|spec)\.tsx?$/, /^test_.*\.py$/, /_test\.py$/, /^conftest\.py$/],
  migrationDirectories: ["migrations"],
  migrationExtension: ".py",
  indexBasenames: ["index.ts", "index.tsx", "__init__.py"],
};

export interface Group<T extends { path: string }> {
  name: GroupName;
  files: T[];
}

function splitPath(path: string): { directories: string[]; basename: string } {
  const segments = path.split("/");
  const basename = segments[segments.length - 1];
  const directories = segments.slice(0, -1);
  return { directories, basename };
}

function isTestFile(path: string): boolean {
  const { directories, basename } = splitPath(path);
  const inTestDirectory = directories.some(
    (directory) =>
      GROUP_RULES.testDirectories.includes(directory) ||
      GROUP_RULES.fixtureDirectories.includes(directory),
  );
  if (inTestDirectory) {
    return true;
  }
  return GROUP_RULES.testBasenames.some((pattern) => pattern.test(basename));
}

function isMigrationFile(path: string): boolean {
  const { directories, basename } = splitPath(path);
  if (!basename.endsWith(GROUP_RULES.migrationExtension)) {
    return false;
  }
  return directories.some((directory) => GROUP_RULES.migrationDirectories.includes(directory));
}

function groupOf(path: string): GroupName {
  if (isTestFile(path)) return "Tests";
  if (isMigrationFile(path)) return "Migrations";
  const { basename } = splitPath(path);
  if (GROUP_RULES.indexBasenames.includes(basename)) return "Index";
  return "Code";
}

/** Non-empty groups in rule order; files keep their input order inside a group. */
export function buildGroups<T extends { path: string }>(files: readonly T[]): Group<T>[] {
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
    if (members) groups.push({ name, files: members });
  }
  return groups;
}

/** The files in the order the sidebar lists them. */
export function groupedOrder<T extends { path: string }>(files: readonly T[]): T[] {
  return buildGroups(files).flatMap((group) => group.files);
}
