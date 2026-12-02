// Exact rational arithmetic. Conversion to Number is reserved for SVG coordinates.
export class Q {
  constructor(n,d=1n){this.n=BigInt(n);this.d=BigInt(d);if(!this.d)throw Error('Zero denominator');if(this.d<0){this.n=-this.n;this.d=-this.d;}}
  static of(v){if(v instanceof Q)return v;if(v===null||v===undefined||v==='')return null;const s=String(v);if(!/^-?\d+(\.\d+)?$/.test(s))throw Error('Invalid exact number');const [a,b='']=s.split('.');return new Q(BigInt(a+b),10n**BigInt(b.length));}
  add(v){v=Q.of(v);return new Q(this.n*v.d+v.n*this.d,this.d*v.d);}
  sub(v){v=Q.of(v);return new Q(this.n*v.d-v.n*this.d,this.d*v.d);}
  mul(v){v=Q.of(v);return new Q(this.n*v.n,this.d*v.d);}
  div(v){v=Q.of(v);return v.n===0n?null:new Q(this.n*v.d,this.d*v.n);}
  fixed(digits=4){const negative=this.n<0n;const abs=negative?-this.n:this.n;const scale=10n**BigInt(digits);const v=(abs*scale*2n/this.d+1n)/2n;let s=v.toString().padStart(digits+1,'0');return (negative&&v!==0n?'-':'')+(digits?s.slice(0,-digits)+'.'+s.slice(-digits):s);}
  number(){return Number(this.n)/Number(this.d);}
}
export const q=Q.of;
export const div=(a,b)=>a==null||b==null?null:q(a).div(b);
export const mul=(a,b)=>a==null||b==null?null:q(a).mul(b);
export const sub=(a,b)=>a==null||b==null?null:q(a).sub(b);
export const token=(raw,decimals)=>raw==null||decimals==null?null:new Q(raw,10n**BigInt(decimals));
export function models(v,m,percentage){
 const zec=mul(v.zecAmount,div(percentage,100)),usd=mul(zec,v.zecPrice),current=div(usd,v.supply),loyalty=div(usd,m.eligibleSupply);
 return {zec,usd,current,loyalty,currentBacking:mul(div(current,v.marketPrice),100),loyaltyBacking:mul(div(loyalty,v.marketPrice),100),currentPremium:div(v.marketPrice,current),loyaltyPremium:div(v.marketPrice,loyalty),multiplier:div(loyalty,current),navImprovement:mul(sub(div(loyalty,current),1),100),backingDifference:sub(mul(div(loyalty,v.marketPrice),100),mul(div(current,v.marketPrice),100)),premiumDifference:sub(div(v.marketPrice,loyalty),div(v.marketPrice,current))};
}
export function reward(w,v,m,decimals,pct){
 const model=models(v,m,pct),balance=token(w.effectiveRaw,decimals),market=mul(balance,v.marketPrice),current=mul(model.zec,div(balance,v.supply));
 const share=w.status==='ELIGIBLE'?div(w.pointsRaw,m.eligiblePointsRaw):q(0);
 const loyalty=w.status==='BANNED'?q(0):mul(model.zec,share),currentUsd=mul(current,v.zecPrice),loyaltyUsd=mul(loyalty,v.zecPrice);
 return {balance,market,share,current,loyalty,currentUsd,loyaltyUsd,difference:sub(loyalty,current),differenceUsd:sub(loyaltyUsd,currentUsd),multiplier:div(loyalty,current),improvement:mul(sub(div(loyalty,current),1),100),currentNav:div(currentUsd,balance),loyaltyNav:div(loyaltyUsd,balance),currentBacking:mul(div(currentUsd,market),100),loyaltyBacking:mul(div(loyaltyUsd,market),100),currentPremium:div(market,currentUsd),loyaltyPremium:div(market,loyaltyUsd),currentValueDifference:sub(currentUsd,market),loyaltyValueDifference:sub(loyaltyUsd,market)};
}
