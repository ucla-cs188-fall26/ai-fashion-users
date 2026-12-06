## Design space

![Design space map](assets/design_space.png)

We place tools that help students make figures along two dimensions:

- **What the student starts from:** a chart type, the data columns, or the finding they want to show.
- **How much the tool justifies its figure:** it just draws it, suggests charts, explains why a chart fits, or explains why *and* checks that the data supports the finding.

A third property is marked by color and shape: **how the tool decides** (the student decides, fixed rules, or generative AI). Every combination could be built, for example a generative tool that starts from a finding and runs a statistical check.

### Systems in the space
| System | Starts from | Justifies | Decides by |
|---|---|---|---|
| Excel, picking a chart yourself | a chart type | just draws it | the student |
| Excel Recommended Charts | data columns you select | suggests charts as previews | fixed rules |
| Tableau Show Me (Mackinlay et al. 2007) | data fields | suggests a chart type, highlights the best one | fixed rules |
| Draco (Moritz et al. 2019) | data fields and partial chart specs | explains through formal design constraints, aimed at visualization designers and tool builders | fixed rules (constraints) |
| From Data to Viz (Holtz and Healy) | the data's format, chosen in a decision tree | explains, with a gallery of common mistakes, but never sees your data | fixed rules (decision tree) |
| ChatGPT data analysis | a request in your own words | explains in plain words and can run code on your data, but its own help page says to review the generated code, outputs, and assumptions before relying on the result | generative AI |
| Tea (Jun et al. 2019) | a hypothesis and the study design | explains and checks assumptions, but for statistical tests, not figures | fixed rules (constraints) |
| **PLOTWISE** | **the finding the student wants to show** | **explains with a cited source for every rule, and checks the data supports the finding with the method that fits how it was collected** | **fixed rules** |

### a. Where PLOTWISE fits, how it compares, and what's novel
Most figure tools cluster in the middle: you give them columns and they suggest a chart. Tools that explain either don't touch your data (From Data to Viz) or speak to experts (Draco). ChatGPT accepts a finding in plain words and can run an analysis, but it leaves checking the method and assumptions to the user. The top-right corner, finding first and checked against the data, was occupied only by Tea, and Tea picks statistical tests, not figures.

PLOTWISE sits in that corner for figures. What's novel is the combination: the student states a finding instead of a chart type, the tool asks how the data was collected (like Tea's study design step), checks the finding with the matching method (separate groups, the same subjects measured twice, or within each level of another variable), and only then builds a figure titled with what the data actually shows. Every explanation comes from the specific rule that passed or failed, with its source.

The trade-off is coverage and speed. PLOTWISE handles fewer kinds of findings than ChatGPT (for example, no overall test across three or more groups), and it asks more questions than Excel.

### b. Why these dimensions
They come from our user research and design goals. A participant told us she already knew her finding ("I did know what I wanted to show. I just didn't know how to make it show it though."), and our expert's first question was "what are you comparing?" That makes *what you start from* the central tension in our problem statement. Design goal 2 is to explain choices so students build intuition, which makes *how much the tool justifies* the second axis. We split "explains" from "explains and checks" because our testing showed that a well-explained figure can still be wrong: on the classic 1908 sleep study, our first version treated paired measurements as separate groups and said "can't tell", while the correct paired check clearly supports the finding. *How it decides* matters because it determines whether the explanation can be trusted and reproduced.

### c. Implicit values, and how they align with our problem
- **Picking a chart yourself** values the user's autonomy and flexibility. It assumes the user already knows which chart fits.
- **Recommenders (Excel, Tableau Show Me)** value speed and staying in the flow of analysis. They assume the user can judge the suggestions.
- **Draco** values formal correctness and perceptual effectiveness. It is expert knowledge for designers and tool builders.
- **From Data to Viz** values education and avoiding common mistakes, but it leaves applying the advice to the user.
- **ChatGPT** values convenience and conversation, and puts the burden of verification on the user.
- **Tea** values statistical validity and transparency.
- **PLOTWISE** values honesty (the figure should match what the data supports), learning (explanations with sources), and privacy (nothing is sent to an AI service). It gives up some speed for these.

These values fit our problem: students don't lack chart options; they lack a way to know which figure is right and why. Our walkthroughs also show a cost. Participants hesitated at the goal and column steps, and one asked why the tool couldn't reach a clear conclusion. The extra questions and checks make the flow longer and add statistical language that students have to read.

**Revised problem statement:** Students and early researchers know the finding they want to show, but chart tools make them start by picking a chart type, and none of them check whether the data actually supports that finding. So students pick figures by how they look, compare several versions, or wait for a mentor, and a convincing figure can still show something the data doesn't support.

### Sources for the other systems
- Excel Recommended Charts: [Microsoft support, "Create a chart with recommended charts"](https://support.microsoft.com/en-us/office/create-a-chart-with-recommended-charts-cd131b77-79c7-4537-a438-8db20cea84c0)
- Tableau Show Me: [Tableau help, "Use Show Me to Start a View"](https://help.tableau.com/current/pro/desktop/en-us/buildauto_showme.htm); Mackinlay, Hanrahan and Stolte, "Show Me: Automatic Presentation for Visual Analysis", IEEE TVCG 2007
- Draco: Moritz et al., ["Formalizing Visualization Design Knowledge as Constraints"](https://idl.uw.edu/papers/draco), IEEE TVCG 2019
- From Data to Viz: [data-to-viz.com](https://www.data-to-viz.com/) by Yan Holtz and Conor Healy
- ChatGPT data analysis: [OpenAI help, "Data analysis with ChatGPT"](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt)
- Tea: Jun et al., "Tea: A High-level Language and Runtime System for Automating Statistical Analysis", UIST 2019
