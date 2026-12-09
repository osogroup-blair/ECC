// WP01 historical Phase 02 closure only. Never changes application bytes or grants dispatch.
import {createSuccessorPostPromotion} from './project-successor-post-promotion.mjs';
import {projectImplementationBlocked} from './project-implementation.mjs';
import {successorExecutionUnresolved} from './project-successor-execution.mjs';
import {successorValidationUnresolved} from './project-successor-validation.mjs';
import {createPhase02ReceiptService,phase02Review} from './legacy-phase02-receipt.mjs';
export function createHistoricalPhase02Acceptance(db,data,root,{available}){
  const verified=createSuccessorPostPromotion(db,data,root,{available:()=>false});
  const idle=()=>available()&&!projectImplementationBlocked(db)&&!successorExecutionUnresolved(db)&&!successorValidationUnresolved(db)&&!db.prepare("SELECT 1 FROM runs WHERE status IN ('running','interrupted') LIMIT 1").get();
  return createPhase02ReceiptService(db,{compile:()=>phase02Review(verified.status()),available:idle});
}
