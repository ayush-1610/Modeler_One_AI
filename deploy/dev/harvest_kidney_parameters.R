# T37 harvest: list the kidney and blood parameters of simulations PK-Sim built, so the GFR-fraction ceiling
# 1 / (FF × fu) is computed from names, units and values the engine gives, never typed from memory.
#
#   Rscript deploy/dev/harvest_kidney_parameters.R <out.json> <dir with .pkml> [<dir with .pkml> ...]
#
# For every pkml: each parameter directly under Organism|Kidney (the organ's own: volume, blood flow, GFR, ...), every
# parameter directly under Organism whose name mentions GFR, flow, hematocrit or plasma, and the same search one level
# down under Organism|Kidney|* containing "GFR". Written as {<pkml file>: {<simulation path>: {value, unit,
# display_unit, display_value, is_formula, formula}}}. Read only: nothing is set or simulated.
suppressPackageStartupMessages({ library(ospsuite); library(jsonlite) })

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: harvest_kidney_parameters.R <out.json> <pkml dir> [...]")
out_file <- args[[1]]
pkml_files <- unlist(lapply(args[-1], list.files, pattern = "\\.pkml$", full.names = TRUE))
if (!length(pkml_files)) stop("no .pkml under ", paste(args[-1], collapse = ", "))

interesting <- function(name) grepl("GFR|flow|Hematocrit|plasma", name, ignore.case = TRUE)

describe <- function(p) {
  formula <- tryCatch(p$formulaString, error = function(e) NULL)
  display <- tryCatch(toUnit(p, p$value, p$displayUnit), error = function(e) NA_real_)
  list(value = p$value, unit = p$unit, display_unit = p$displayUnit, display_value = display,
       is_formula = isTRUE(p$isFormula), formula = if (is.null(formula)) "" else formula)
}

harvest <- setNames(list(), character(0))
for (pkml in pkml_files) {
  sim <- loadSimulation(pkml, loadFromCache = FALSE)
  kidney <- getAllParametersMatching("Organism|Kidney|*", sim)
  organism <- Filter(function(p) interesting(p$name), getAllParametersMatching("Organism|*", sim))
  deeper <- Filter(function(p) grepl("GFR", p$name), getAllParametersMatching("Organism|Kidney|*|*", sim))
  found <- setNames(list(), character(0))
  for (p in c(kidney, organism, deeper)) {
    path <- sub(paste0("^", sim$root$name, "\\|"), "", p$path)   # relative to the simulation, as read_parameters wants
    found[[path]] <- describe(p)
  }
  cat(sprintf("%s (%s): %d parameters\n", basename(pkml), sim$name, length(found)))
  harvest[[basename(pkml)]] <- found[order(names(found))]
}
write_json(harvest, out_file, auto_unbox = TRUE, digits = NA, pretty = TRUE)
cat("written:", out_file, "\n")
