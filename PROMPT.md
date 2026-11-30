# Prompt used to build this dashboard (Claude, Nov 30 2026)

The dashboard was built with Claude over a short series of instructions. They are reproduced here as given.

## Instruction 1: the brief
> Read the following task (picture attached: the course assignment) and let's build it step by step:
> First) country to be monitored will be Brazil (vs multiple/customizable benchmark. Let's use US for now)
> Second) economic performance indicators: relative purchase power, real exchange rate, GDP and GDP growth, Inflation, Interest rate (real and nominal), Unemployment rate, Taxa de inadimplência
> Third) sources: what are credible sources for each of these indicators that you can easily connect with for frequent updates?
> Fourth) Building the app - draft me a first version of how you would present the information and we'll adjust/build from there
> Fifth) Automated update - describe me how the app will automatically update with new information, what are the sources and frequency of update
> Sixth) Validation - create a validation mechanism that we can use to know whether the information matches official sources

## Instruction 2: revisions and build
> - Country benchmark options: keep just as US for now
> - Make the date/period dropdown as last 1Y, Last 5Y, Customized (opens a dropdown for me to select starting year)
> - Add another indicator: IBOVESPA market cap
> - Keep the indicator charts on a 1 column list, and add a column with a brief explanation of what that indicator shows, and 1 column with the latest media coverage of that topic (and when, and what sources were used). These two "insight columns" should be connected to Claude so it's able to update them every time the app is refreshed
> - On GDP vs. BCB's IBC-Br, sounds good, but keep it very clear that these are different
> - I agree to every other point you proposed
>
> I have a github account. I don't know what FRED API is, can we work around this?
> Please run an actual first version of the code and tell me what to do, step by step, to have this running on github or wherever else

## Design decisions agreed along the way
- Sources: Banco Central do Brasil (SGS, Focus/Olinda), IBGE (SIDRA), B3, World Bank, and FRED's public CSV for US series (no API key).
- Real exchange rate: own bilateral calculation plus the BCB indices, all rebased to a 2000-to-latest average of 100.
- Relative PPP: PTAX vs the rate implied by IPCA/CPI, normalised so the average gap since 2000 is zero. World Bank ICP factor shown as an absolute-PPP benchmark.
- Real rates: ex-ante (Focus / Cleveland Fed expectations) and ex-post (realised 12-month inflation), via the Fisher equation.
- Inadimplência: BCB 90+ days measure. The US 30+ days delinquency is shown with a caveat that it is not like-for-like.
- Automation: GitHub Actions (weekdays, after PTAX publication) feeding GitHub Pages; three-layer validation.
