from skfolio.optimization import MeanRisk
from skfolio import RiskMeasure
def allocation(returns):
    if len(returns)<100 or returns.shape[1]<4:
        raise ValueError("Need at least 100 observations and four assets")
    model=MeanRisk(risk_measure=RiskMeasure.VARIANCE,min_weights=0,max_weights=.30)
    model.fit(returns)
    return dict(zip(returns.columns,map(float,model.weights_)))
