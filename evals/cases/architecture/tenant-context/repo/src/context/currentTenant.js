let activeTenantId;

export function setCurrentTenant(tenantId) {
  activeTenantId = tenantId;
}

export function getCurrentTenant() {
  return activeTenantId;
}
