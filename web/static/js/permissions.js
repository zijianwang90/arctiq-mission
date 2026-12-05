// Who can do what with each schema, computed from the access model that
// /api/grants serves (src/platform/grants.yaml, flattened).
//
// Reading a schema needs USE CATALOG on its catalog (or owning the catalog),
// USE SCHEMA, and SELECT. Owning a schema allows everything in it.

const READ = new Set(["SELECT", "ALL PRIVILEGES"]);
const USE_SCHEMA = new Set(["USE SCHEMA", "ALL PRIVILEGES"]);
const USE_CATALOG = new Set(["USE CATALOG", "ALL PRIVILEGES"]);

const find = (model, catalog, schema) =>
  model.objects.find((o) => o.catalog === catalog && o.schema === schema);
const holds = (object, principal, wanted) =>
  (object?.grants?.[principal] ?? []).some((p) => wanted.has(p));

// "owns", "reads", "delivers" (writes source files into volumes), or "none".
export function accessLevel(model, catalog, schema, principal) {
  const object = find(model, catalog, schema);
  if (!object) return "none";
  if (object.owner === principal) return "owns";
  const catalogObject = find(model, catalog, null);
  const entersCatalog = catalogObject?.owner === principal
    || holds(catalogObject, principal, USE_CATALOG);
  if (!entersCatalog || !holds(object, principal, USE_SCHEMA)) return "none";
  if (holds(object, principal, READ)) return "reads";
  if (holds(object, principal, new Set(["WRITE VOLUME"]))) return "delivers";
  return "none";
}

export function accessMatrix(model) {
  const catalogs = [...new Set(model.objects.map((o) => o.catalog))];
  return {
    principals: model.principals,
    catalogs: catalogs.map((catalog) => ({
      name: catalog,
      owner: find(model, catalog, null)?.owner,
      rows: model.objects
        .filter((o) => o.catalog === catalog && o.schema !== null)
        .map((o) => ({
          schema: o.schema,
          cells: model.principals.map((p) => accessLevel(model, catalog, o.schema, p.key)),
        })),
    })),
  };
}

export function readable(model, principal) {
  return model.objects
    .filter((o) => o.schema !== null)
    .filter((o) => ["owns", "reads"].includes(accessLevel(model, o.catalog, o.schema, principal)))
    .map((o) => `${o.catalog}.${o.schema}`);
}

// The colour family of a principal on every slide: its domain, or the platform.
export function domainOf(principal) {
  if (principal.startsWith("distribution")) return "distribution";
  if (principal.startsWith("finance")) return "finance";
  return "platform";
}
