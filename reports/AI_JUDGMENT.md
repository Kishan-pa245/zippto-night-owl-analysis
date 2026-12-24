# AI judgment

AI helped draft the cleaning and analysis workflow, calculate the requested metrics, and turn the results into report-ready summaries. I checked its work by rerunning the pipeline, validating the cleaned data, and independently recomputing key order, refund, repeat-rate, contribution, and experiment metrics from the processed files.

One specific AI mistake was using the last delivered-order date as the end of the night-store-cost period. The cleaned dataset also contains orders on the following date, so that version omitted one store-night and overstated night contribution. Comparing the calculation with the full cleaned-data date range exposed the error. The code now uses the last cleaned order timestamp, includes all 57 store-nights, and the pipeline was rerun to verify the corrected result.
