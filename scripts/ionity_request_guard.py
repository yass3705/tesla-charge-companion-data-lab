"""Stop shared IONITY acquisition on refusals/rate limits without logging raw replies."""
import json,threading,time
import urllib.request,urllib.error
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor,as_completed,CancelledError
class AcquisitionStopped(RuntimeError):pass
class Guard:
    def __init__(self):
        self.lock=threading.Lock();self.event=threading.Event();self.result=None;self.calls=0
    def begin(self):
        with self.lock:
            if self.event.is_set():raise AcquisitionStopped("acquisition_stopped")
            self.calls+=1
    def stop(self,reason,status=None,retry=None):
        priority={"country_data_shape":1,"transport":2,"response_unparseable":2,"provider_http_error":3,"provider_retry_after":4,"provider_rate_limited":5,"provider_refused":6}
        with self.lock:
            previous=self.result
            waits=[x for x in (retry,previous["retryAfterSeconds"] if previous else None) if x is not None]
            if previous is None or priority[reason]>priority[previous["reason"]]:
                self.result={"reason":reason,"httpStatus":status,"retryAfterSeconds":retry}
            self.result["retryAfterSeconds"]=max(waits) if waits else None
            self.event.set()
        raise AcquisitionStopped("acquisition_stopped")
    def report(self):
        with self.lock:return {**(self.result or {"reason":"unknown","httpStatus":None,"retryAfterSeconds":None}),"requestsStarted":self.calls}
def retry_after(value):
    if not value:return None
    try:
        if str(value).strip().isdigit():return int(str(value).strip())
        t=parsedate_to_datetime(str(value))
        if t.tzinfo is None:t=t.replace(tzinfo=timezone.utc)
        return max(0,int((t-datetime.now(timezone.utc)).total_seconds())+1)
    except (ValueError,TypeError,OverflowError):return None
def request_json(url,headers,guard,attempts=4):
    for attempt in range(attempts):
        guard.begin()
        try:
            req=urllib.request.Request(url,headers=headers,method="GET")
            with urllib.request.urlopen(req,timeout=35) as response:
                status=int(getattr(response,"status",200))
                if status!=200:guard.stop("provider_http_error",status)
                raw=response.read(12*1024*1024+1)
                if len(raw)>12*1024*1024:guard.stop("response_unparseable")
                try:payload=json.loads(raw.decode("utf-8"))
                except (ValueError,UnicodeError):guard.stop("response_unparseable")
                if not isinstance(payload,dict):guard.stop("response_unparseable")
                return payload
        except urllib.error.HTTPError as error:
            status=error.code;wait=retry_after(error.headers.get("Retry-After") if error.headers else None)
            if status==429:guard.stop("provider_rate_limited",status,wait)
            if status in (401,403,412):guard.stop("provider_refused",status,wait)
            if wait is not None:guard.stop("provider_retry_after",status,wait)
            if status<500:guard.stop("provider_http_error",status)
            if attempt+1==attempts:guard.stop("transport",status)
        except (urllib.error.URLError,OSError):
            if attempt+1==attempts:guard.stop("transport")
        if guard.event.wait(0.75*(2**attempt)):raise AcquisitionStopped("acquisition_stopped")
    guard.stop("transport")
def verified_map(items,worker,workers,guard):
    result=[];errors=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(worker,x) for x in items]
        for future in as_completed(futures):
            try:
                value=future.result()
                if value is not None:result.append(value)
            except CancelledError:
                continue
            except AcquisitionStopped as exc:
                errors.append(exc)
                for other in futures:other.cancel()
            except (ValueError,KeyError,TypeError,AttributeError) as exc:
                errors.append(exc)
                try:guard.stop("country_data_shape")
                except AcquisitionStopped:pass
                for other in futures:other.cancel()
            except Exception as exc:
                errors.append(exc)
                try:guard.stop("transport")
                except AcquisitionStopped:pass
                for other in futures:other.cancel()
        # The pool waits for already-started requests, so a provider refusal can
        # override an earlier shape failure before the wrapper sees the result.
    if errors or guard.event.is_set():raise AcquisitionStopped("acquisition_stopped")
    return result
def emit_failure(country,guard,reason=None):
    if reason and not guard.event.is_set():
        try:guard.stop(reason)
        except AcquisitionStopped:pass
    print("TCC_IONITY_RESULT "+json.dumps({"country":country,**guard.report()},sort_keys=True))
