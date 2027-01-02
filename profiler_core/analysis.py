from decimal import Decimal, localcontext, Context
from fractions import Fraction as F
from profiler_core.contracts.catalogue import CAT

ARMS = ("baseline", "candidate")


def number(x):
    return int(x) if x.denominator == 1 else str(x)


def missing(code):
    return dict(unavailable=code)


def describe(values, additive=True, levels=True):
    xs = sorted(map(F, values))
    n = len(xs)
    if not n:
        return dict(n=0, unavailable="NO_VALUES")

    def q(p, data=xs):
        i, r = divmod((n-1)*p, 100)
        return data[i] + (data[min(i+1,n-1)]-data[i])*r/100

    mean = sum(xs)/n
    med = q(50)
    out = dict(n=n, minimum=number(xs[0]), maximum=number(xs[-1]), mean=number(mean),
               median=number(med), iqr=number(q(75)-q(25)), p95=number(q(95)),
               mad=number(q(50, sorted(abs(x-med) for x in xs))),
               sd=missing("SMALL_SAMPLE"))
    if additive:
        out["sum"] = number(sum(xs))
    if levels:
        out["cv"] = missing("ZERO_MEAN" if not mean else "SMALL_SAMPLE")
    if n > 1:
        variance = sum((x-mean)**2 for x in xs)/(n-1)
        with localcontext(Context(prec=18)):
            sd = (Decimal(variance.numerator)/variance.denominator).sqrt()
            out["sd"] = str(sd)
            if levels and mean > 0:
                out["cv"] = str(sd*mean.denominator/mean.numerator)
    return out


def policy(key):
    m = CAT[key]
    direction = "context"
    if key in ("app.cycles","alloc.peak","alloc.failures","alloc.errors","heap.pressure",
               "heap.occupied","heap.live","task.late_ticks") or key.endswith("_max"):
        direction = "lower"
    if key in ("heap.free","heap.largest"):
        direction = "higher"
    if key in ("task.completed","task.exceptions","task.censored","vm.unmatched",
               "task.ready_n","task.response_n","task.wake_n"):
        direction = "information"
    kind = ("per-run maximum" if key.endswith("_max") or key=="task.late_ticks" else
            "per-run peak" if key=="alloc.peak" else
            "equal-weight run ratio" if m["unit"]=="ppm" else
            "snapshot" if key.startswith("heap.") else "run total")
    return dict(unit=m["unit"], direction=direction, population=kind,
                additive=kind=="run total", boundary=m["boundary"])


def change(a,b,key):
    delta = b-a
    out = dict(delta=delta, relative=missing("ZERO_BASELINE"), percent=missing("ZERO_BASELINE"))
    if a:
        out.update(relative=number(F(delta,a)), percent=number(F(100*delta,a)))
    if key=="app.cycles":
        out.update(reduction_percent=number(F(-100*delta,a)) if a else missing("ZERO_BASELINE"),
                   speedup=number(F(a,b)) if b else missing("ZERO_CANDIDATE"))
    if key=="alloc.failures" and b>a:
        out["warning"]="INCREASED_FAILURES"
    return out


def effects(pairs,key,threshold=None):
    pol = policy(key)
    good = [p for p in pairs if not p["reasons"]]
    orders = {o:[p for p in good if p["order"]==o] for o in ("AB","BA")}
    limits = ["INDEPENDENCE_UNVERIFIED","MULTIPLE_METRICS_EXPLORATORY"]
    if len(good)!=len(pairs):
        limits.append("MISSING_PAIRS")
    if len(orders["AB"])!=len(orders["BA"]):
        limits.append("ORDER_IMBALANCE")
    if len(good)<2:
        limits.append("SMALL_SAMPLE")
    out = dict(complete=len(good),incomplete=len(pairs)-len(good),effective_n=len(good),
               uncertainty=dict(interval=missing("DESCRIPTIVE_ONLY"),limitations=limits))
    if not good:
        return out
    for p in good:
        p.update(change(p["baseline"],p["candidate"],key))
    def spread(rows):
        return describe([p["delta"] for p in rows],False,False)
    strata = {o:spread(rows) for o,rows in orders.items()}
    if all(orders.values()) and strata["AB"]["median"]!=strata["BA"]["median"]:
        limits.append("ORDER_DIFFERENCE")
    levels = {arm:describe([p[arm] for p in good],pol["additive"]) for arm in ARMS}
    for arm in ARMS:
        seq = [p[arm] for p in good]
        if len(seq)>=3 and (all(x<y for x,y in zip(seq,seq[1:])) or
                            all(x>y for x,y in zip(seq,seq[1:]))):
            limits.append("MONOTONE_"+arm.upper())
    diff = spread(good)
    if diff["maximum"]==diff["minimum"]:
        limits.append("NO_OBSERVED_SPREAD")
    a,b = [F(levels[arm]["mean"]) for arm in ARMS]
    ratio = [F(p["candidate"],p["baseline"]) for p in good if p["baseline"]]
    # Avoid unbounded denominator products for long series of unlike fractions.
    average = missing("ZERO_BASELINE")
    if len(ratio)==len(good):
        if len(ratio)<=128:
            average = number(sum(ratio)/len(ratio))
        else:
            with localcontext(Context(prec=36)):
                average = str(sum(Decimal(r.numerator)/r.denominator for r in ratio)/len(ratio))
    out.update(matched=levels, paired_difference=diff, by_order=strata,
               difference_means=number(b-a),
               difference_medians=number(F(levels["candidate"]["median"])-F(levels["baseline"]["median"])),
               ratio_means=number(b/a) if a else missing("ZERO_BASELINE"),
               mean_ratios=average,
               increased=sum(p["delta"]>0 for p in good), decreased=sum(p["delta"]<0 for p in good),
               unchanged=sum(p["delta"]==0 for p in good))
    sign = {"lower":-1,"higher":1}.get(pol["direction"])
    if sign:
        value = sign*F(diff["median"])
        out.update(improvements=sum(sign*p["delta"]>0 for p in good),
                   regressions=sum(sign*p["delta"]<0 for p in good),
                   direction="favorable" if value>0 else "adverse" if value<0 else "unchanged")
        if threshold is not None:
            out.update(threshold=number(threshold), practical=bool(value and abs(value)>=threshold))
    return out


