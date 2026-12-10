// A read-only discovery gate, not a live dispatch or model availability grant.
// API 1.2.0's published capabilities contract does not advertise adaptiveRouting.
// Distinguish genuinely absent from malformed or explicitly denied capability.
import {featureState} from './discovery.mjs';
export function assessNativeRouterDiscovery(result){
 const m=result.manifest,checks=result.checks??{};
 const required=['attemptAccounting','requestDeadlines','toolContractValidation','chat','streaming','usageLookup'];
 const available=required.every(k=>featureState(m?.features?.[k])==='advertised_available');
 const identity=typeof m?.buildCommit==='string'&&m.buildCommit===result.health?.gitSha;
 const adaptive=featureState(m?.features?.adaptiveRouting);
 const omission=m?.apiVersion==='1.2.0'&&m.adaptiveRoutingField==='absent'&&adaptive==='unverified';
 const adaptiveContract=adaptive==='advertised_available'?'advertised':omission?'not_advertised_by_api_1_2_0':'blocked';
 const endpoints=checks.credential?.state==='local_ready'&&checks.health?.state==='verified'&&checks.readiness?.state==='http_ready'&&checks.capabilities?.state==='verified'&&checks.usage?.state==='empty_lookup_verified';
 return {passed:!!(endpoints&&identity&&available&&adaptiveContract!=='blocked'),adaptiveContract,adaptiveRoutingQualified:false,buildIdentityMatched:identity,requiredFeatures:required,requiredFeaturesAdvertised:available,wireCompatibilityQualified:false,accountingSettlementQualified:false,dispatchAllowed:false};
}
