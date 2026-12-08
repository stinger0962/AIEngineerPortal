export function sessionPreview() {
  return process.env.NODE_ENV==="development" && process.env.YANG_SESSION_PREVIEW==="1";
}

export function sessionReleased() {
  return process.env.NODE_ENV==="production" && process.env.YANG_PRODUCTION==="1";
}

export function sessionAvailable() { return sessionPreview() || sessionReleased(); }

export function sessionOriginAllowed(origin:string|null,host:string|null) {
  if(sessionReleased()) return origin==="https://portal.leipan.cc" && host==="portal.leipan.cc";
  return !!origin && /^http:\/\/(?:127\.0\.0\.1|localhost):\d{1,5}$/u.test(origin) && new URL(origin).host===host;
}

export async function readBoundedJson(request:Request,limit=2048):Promise<unknown> {
  if(!request.body)throw new Error("missing request");
  const reader=request.body.getReader();
  const decoder=new TextDecoder("utf-8",{fatal:true});
  let size=0, data="";
  try {
    for(;;){
      const {value,done}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      if(size>limit){void reader.cancel().catch(()=>{});throw new RangeError("request too large");}
      data+=decoder.decode(value,{stream:true});
    }
    return JSON.parse(data+decoder.decode());
  } finally {reader.releaseLock();}
}
