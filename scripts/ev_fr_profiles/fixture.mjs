// No HTTP. All data in this module is generated, never read from earlier runs.
export function open(){
  const ids=Array.from({length:201},(_,i)=>String(i+100));
  const edges=node=>({pageInfo:{hasNextPage:false},edges:[{node}]});
  let n=0;
  return {
    tileReply(t){
      const list=n++===0?ids:[];
      return {status:200,tile:{...t,ids:list,pointFeatures:list.map(id=>[id,48,2]),positionConflictCount:0}};
    },
    detailReply(_query,_vars,_options,targets){
      const data={};
      for(const [i,id] of targets.entries()){
        if(!ids.includes(id))throw Error('non-fixture request');
        const plug={pk:'p'+id,kilowatts:22,standard:{name:'IEC_62196_T2'},
          priceComponents:[{__typename:'ConsumptionRate',formattedValue:'1 EUR'}]};
        data['s'+i]={chargingLocationPk:id,evses:edges({pk:'u'+id,physicalReference:'FRTEST'+id,
          status:'AVAILABLE',connectors:edges(plug)})};
      }
      return {status:200,ms:1,json:{data}};
    }
  };
}
