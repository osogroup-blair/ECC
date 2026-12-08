// Advisory projection only; never modifies the saved acceptance plan or grants authority.
export function acceptanceView(preparation,decision){
 const x=preparation;if(!x||x.status==='blocked')return x;
 const rows=decision?.comparison,req=decision?.request;
 const valid=decision?.definitionId==='DEC-006'&&decision?.kind==='requirement_assessment'&&req?.status==='received'&&req.integrity===true&&Array.isArray(rows)&&rows.length===5&&rows.every((r,i)=>r.requirement==='R0'+(i+1));
 const assessment=valid?{state:rows.every(r=>r.state==='agrees'&&r.assessment==='pass_supported'&&r.controllerPassed===true&&r.reviewerVerdict==='pass')?'all_agree':'review_required',agrees:rows.filter(r=>r.state==='agrees').length,total:5,requestId:req.id,authority:'advisory_only'}:{state:req?'unverified':'not_evaluated',agrees:null,total:5,requestId:req?.id??null,authority:'advisory_only'};
 return {...x,requirementAssessment:assessment};
}
export function acceptanceSummary(x){if(!x)return null;if(x.status==='blocked')return {status:'blocked',validationId:x.validationId??null};return {status:x.status,fingerprint:x.fingerprint,created:x.created??null,validationId:x.plan.binding.validationId,candidateId:x.plan.binding.candidateId,artifactHash:x.plan.binding.artifactHash,requirementsPassed:x.plan.policy.requirementsPassed,checksPassed:x.plan.policy.checksPassed,observationsPendingReview:x.plan.observationsPendingReview,producerCheckpoints:x.plan.binding.producerCheckpoints.state,ownerApproval:x.plan.policy.ownerApproval,promotionAuthorized:x.plan.policy.promotionAuthorized,productionAccepted:x.plan.policy.productionAccepted,requirementAssessment:x.requirementAssessment};}
