# =============================================================================
# Has Money Started Buying More Wins?
# The Changing Payroll-Winning Link in MLB, 1988-2025
# ECON 385 term project -- R code for the first draft (Patrick Dyer)
#
# HOW TO RUN
#   1. Put this script in the same folder as the original data files:
#        lahman_Teams.csv                 Lahman Database (SABR), 2025 release
#        lahman_Salaries.csv              Lahman Database (SABR), 2025 release
#        spotrac_payroll_2011_2018.csv    Spotrac end-of-season payrolls
#        spotrac_payroll_2019_2025.csv    Spotrac end-of-season payrolls
#        census_cbsa_est2021_alldata.csv  U.S. Census Bureau metro populations
#        market_size.csv                  franchise -> metro area crosswalk
#        cots_payroll_check.csv           Cot's payrolls (used only to verify)
#   2. In RStudio: Session > Set Working Directory > To Source File Location
#   3. Run the whole script. It cleans and merges the raw files, writes the two
#      analysis datasets, and saves every table and figure in the paper to a
#      folder called "output".
#
# PACKAGES
#   Base R does almost everything. Two packages are used only for standard
#   errors clustered by franchise (Section 10):
#     install.packages(c("sandwich", "lmtest"))
# =============================================================================

library(sandwich)  # vcovCL(): standard errors clustered by franchise
library(lmtest)    # coeftest(), waldtest(): tests using those standard errors

dir.create("output", showWarnings = FALSE)


# -----------------------------------------------------------------------------
# 1. Import the original data
# -----------------------------------------------------------------------------
teams_raw    <- read.csv("lahman_Teams.csv", fileEncoding = "UTF-8-BOM",
                         stringsAsFactors = FALSE)
salaries_raw <- read.csv("lahman_Salaries.csv", stringsAsFactors = FALSE)
spotrac_raw  <- rbind(read.csv("spotrac_payroll_2011_2018.csv", stringsAsFactors = FALSE),
                      read.csv("spotrac_payroll_2019_2025.csv", stringsAsFactors = FALSE))
census_raw   <- read.csv("census_cbsa_est2021_alldata.csv", encoding = "latin1",
                         colClasses = c(CBSA = "character"), stringsAsFactors = FALSE)
markets      <- read.csv("market_size.csv", colClasses = c(cbsa_code = "character"),
                         stringsAsFactors = FALSE)
cots         <- read.csv("cots_payroll_check.csv")


# -----------------------------------------------------------------------------
# 2. Team records (Lahman Teams), 1987-2025
# -----------------------------------------------------------------------------
# 1987 is kept only so that 1988 has a value for last season's win %.
teams <- subset(teams_raw, yearID >= 1987 & yearID <= 2025,
                select = c(yearID, teamID, teamIDBR, franchID, name,
                           G, W, L, DivWin, WCWin))
names(teams)[names(teams) == "yearID"] <- "season"

# Winning percentage (used instead of wins because 1994, 1995, and 2020
# were shortened seasons)
teams$win_pct <- teams$W / (teams$W + teams$L)

# Made the playoffs = division winner or wild card. No postseason in 1994.
teams$made_playoffs <- as.integer(teams$DivWin == "Y" | teams$WCWin == "Y")
teams$made_playoffs[teams$season == 1994] <- NA

# Last season's win % for the same franchise. Missing for an expansion
# team's first season (1993 Rockies and Marlins, 1998 Diamondbacks and Rays).
prev <- match(paste(teams$franchID, teams$season - 1),
              paste(teams$franchID, teams$season))
teams$prior_win_pct <- teams$win_pct[prev]


# -----------------------------------------------------------------------------
# 3. Team payrolls from Lahman player salaries, 1988-2016
# -----------------------------------------------------------------------------
sal <- subset(salaries_raw, yearID >= 1988)
lahman_pay <- aggregate(salary ~ yearID + teamID, data = sal,
                        FUN = function(x) c(total = sum(x), top = max(x), n = length(x)))
lahman_pay <- data.frame(season         = lahman_pay$yearID,
                         teamID         = lahman_pay$teamID,
                         payroll_lahman = lahman_pay$salary[, "total"],
                         top_salary     = lahman_pay$salary[, "top"],
                         n_players      = lahman_pay$salary[, "n"])
nrow(lahman_pay)  # 840 team-seasons (26, then 28, then 30 teams)

# The thinnest salary records. 1991 Montreal lists only 17 players, so it is
# flagged; the next-thinnest team-season lists 21.
head(lahman_pay[order(lahman_pay$n_players), c("season", "teamID", "n_players")], 5)


# -----------------------------------------------------------------------------
# 4. Spotrac end-of-season payrolls, 2011-2025
# -----------------------------------------------------------------------------
# Spotrac's team codes match Lahman's Baseball-Reference codes (teamIDBR)
# except for five teams.
recode <- c(KC = "KCR", SD = "SDP", SF = "SFG", TB = "TBR", WSH = "WSN")
spotrac <- data.frame(
  season          = spotrac_raw$season,
  teamIDBR        = ifelse(spotrac_raw$team %in% names(recode),
                           recode[spotrac_raw$team], spotrac_raw$team),
  payroll_spotrac = spotrac_raw$payroll
)
nrow(spotrac)  # 450 = 30 teams x 15 seasons


# -----------------------------------------------------------------------------
# 5. Merge into one team-season panel, 1988-2025
# -----------------------------------------------------------------------------
mlb <- merge(teams, lahman_pay, by = c("season", "teamID"), all.x = TRUE)
mlb <- merge(mlb, spotrac, by = c("season", "teamIDBR"), all.x = TRUE)

stopifnot(sum(!is.na(mlb$payroll_lahman)) == 840)   # every Lahman payroll matched
stopifnot(sum(!is.na(mlb$payroll_spotrac)) == 450)  # every Spotrac payroll matched

mlb <- subset(mlb, season >= 1988)
nrow(mlb)  # 1,110 team-seasons

# Relative payroll = team payroll / league-average payroll that season.
# Lahman is used through 2016 and Spotrac from 2017 on; both are kept for the
# 2011-2016 overlap so the two sources can be compared.
relative <- function(x, season) x / ave(x, season, FUN = function(v) mean(v, na.rm = TRUE))
mlb$rel_payroll_lahman  <- relative(mlb$payroll_lahman,  mlb$season)
mlb$rel_payroll_spotrac <- relative(mlb$payroll_spotrac, mlb$season)
mlb$payroll_source <- ifelse(mlb$season <= 2016, "Lahman", "Spotrac")
mlb$rel_payroll <- ifelse(mlb$season <= 2016, mlb$rel_payroll_lahman, mlb$rel_payroll_spotrac)
mlb$payroll_m   <- ifelse(mlb$season <= 2016, mlb$payroll_lahman, mlb$payroll_spotrac) / 1e6
stopifnot(!any(is.na(mlb$rel_payroll)))

# Share of payroll paid to the highest-paid player (1988-2016 only)
mlb$top_player_share <- mlb$top_salary / mlb$payroll_lahman
mlb$flag_incomplete_salary <- as.integer(!is.na(mlb$n_players) & mlb$n_players < 20)


# -----------------------------------------------------------------------------
# 6. Market size (metro-area population)
# -----------------------------------------------------------------------------
# Populations come straight from the Census file (April 1, 2020 estimates
# base) by CBSA code; Toronto and Montreal use the Statistics Canada 2021
# Census figures recorded in market_size.csv.
census <- subset(census_raw, LSAD == "Metropolitan Statistical Area")
markets$census_name <- census$NAME[match(markets$cbsa_code, census$CBSA)]
markets$population  <- ifelse(markets$cbsa_code == "",
                              markets$canada_cma_pop_2021,
                              census$ESTIMATESBASE2020[match(markets$cbsa_code, census$CBSA)])
stopifnot(!any(is.na(markets$population)))
markets[, c("franchID", "location", "first_season", "last_season",
            "census_name", "population", "mlb_teams_in_metro")]
write.csv(markets, "output/market_size_verified.csv", row.names = FALSE)

mlb$metro_pop_m <- NA
mlb$mlb_teams_in_metro <- NA
for (i in seq_len(nrow(markets))) {
  rows <- mlb$franchID == markets$franchID[i] &
          mlb$season >= markets$first_season[i] &
          mlb$season <= markets$last_season[i]
  mlb$metro_pop_m[rows]        <- markets$population[i] / 1e6
  mlb$mlb_teams_in_metro[rows] <- markets$mlb_teams_in_metro[i]
}
stopifnot(!any(is.na(mlb$metro_pop_m)))
mlb$shared_market <- as.integer(mlb$mlb_teams_in_metro == 2)


# -----------------------------------------------------------------------------
# 7. Time variables
# -----------------------------------------------------------------------------
# Eras defined by the league's institutional changes
mlb$era <- cut(mlb$season, breaks = c(1987, 1994, 2002, 2011, 2021, 2025),
               labels = c("1988-94", "1995-2002", "2003-11", "2012-21", "2022-25"))
# Linear time trend measured in decades since 1988 (0 in 1988, 3.7 in 2025)
mlb$trend10 <- (mlb$season - 1988) / 10
mlb$short_season <- as.integer(mlb$season %in% c(1994, 1995, 2020))
mlb$spotrac <- as.integer(mlb$payroll_source == "Spotrac")

mlb <- mlb[order(mlb$season, mlb$franchID), ]
panel_vars <- c("season", "franchID", "teamID", "teamIDBR", "name", "era", "trend10",
                "G", "W", "L", "win_pct", "prior_win_pct", "made_playoffs",
                "payroll_m", "rel_payroll", "payroll_source",
                "rel_payroll_lahman", "rel_payroll_spotrac",
                "top_player_share", "n_players", "flag_incomplete_salary",
                "metro_pop_m", "shared_market", "short_season")
write.csv(mlb[, panel_vars], "output/mlb_team_seasons_1988_2025.csv", row.names = FALSE)


# -----------------------------------------------------------------------------
# 8. Data checks promised in the Data Verification stage
# -----------------------------------------------------------------------------
# (a) Lahman vs. Spotrac in the six overlap years (2011-2016)
overlap <- subset(mlb, season >= 2011 & season <= 2016)
cor(overlap$rel_payroll_lahman, overlap$rel_payroll_spotrac)
coef(lm(win_pct ~ rel_payroll_lahman,  data = overlap))[2]
coef(lm(win_pct ~ rel_payroll_spotrac, data = overlap))[2]

# (b) Spotrac vs. Cot's Baseball Contracts year-end payroll (2011-2025) and
#     Lahman vs. Cot's opening-day payroll (2000-2016)
chk <- merge(mlb[, c("season", "franchID", "payroll_m", "rel_payroll",
                     "rel_payroll_lahman", "rel_payroll_spotrac")],
             cots, by = c("season", "franchID"))
chk$cots_rel_ye <- relative(chk$cots_year_end_payroll, chk$season)
chk$cots_rel_od <- relative(chk$cots_opening_day_payroll, chk$season)
spot_chk <- subset(chk, season >= 2011)
lahm_chk <- subset(chk, season <= 2016)
verification <- data.frame(
  check = c("Lahman vs. Spotrac relative payroll, 2011-2016",
            "Spotrac vs. Cot's year-end relative payroll, 2011-2025",
            "Lahman vs. Cot's opening-day relative payroll, 2000-2016"),
  n = c(nrow(overlap), nrow(spot_chk), nrow(lahm_chk)),
  correlation = c(cor(overlap$rel_payroll_lahman, overlap$rel_payroll_spotrac),
                  cor(spot_chk$rel_payroll_spotrac, spot_chk$cots_rel_ye),
                  cor(lahm_chk$rel_payroll_lahman, lahm_chk$cots_rel_od)),
  median_abs_pct_diff = c(
    median(abs(overlap$rel_payroll_spotrac / overlap$rel_payroll_lahman - 1)) * 100,
    median(abs(spot_chk$rel_payroll_spotrac / spot_chk$cots_rel_ye - 1)) * 100,
    median(abs(lahm_chk$rel_payroll_lahman / lahm_chk$cots_rel_od - 1)) * 100)
)
verification
write.csv(verification, "output/verification_checks.csv", row.names = FALSE)


# -----------------------------------------------------------------------------
# 9. Summary statistics
# -----------------------------------------------------------------------------
summ <- function(x) c(N = sum(!is.na(x)), Mean = mean(x, na.rm = TRUE),
                      SD = sd(x, na.rm = TRUE), Min = min(x, na.rm = TRUE),
                      Max = max(x, na.rm = TRUE))
table1 <- rbind(
  "Winning percentage"                 = summ(mlb$win_pct),
  "Last season's winning percentage"   = summ(mlb$prior_win_pct),
  "Relative payroll (team / league avg.)" = summ(mlb$rel_payroll),
  "Payroll ($ millions, nominal)"      = summ(mlb$payroll_m),
  "Metro population (millions)"        = summ(mlb$metro_pop_m),
  "Top player's share of payroll (1988-2016)" = summ(mlb$top_player_share),
  "Made playoffs (1 = yes; excl. 1994)" = summ(mlb$made_playoffs)
)
round(table1, 3)
write.csv(round(table1, 4), "output/table1_summary_stats.csv")

# Categorical variables
categorical <- rbind(
  data.frame(variable = "Made playoffs", category = c("1", "0", "Missing (1994)"),
             count = c(sum(mlb$made_playoffs == 1, na.rm = TRUE),
                       sum(mlb$made_playoffs == 0, na.rm = TRUE),
                       sum(is.na(mlb$made_playoffs)))),
  data.frame(variable = "Payroll source", category = c("Lahman (1988-2016)", "Spotrac (2017-2025)"),
             count = as.vector(table(mlb$payroll_source))),
  data.frame(variable = "Shared metro market", category = c("1", "0"),
             count = c(sum(mlb$shared_market), sum(mlb$shared_market == 0))),
  data.frame(variable = "Short season (1994, 1995, 2020)", category = c("1", "0"),
             count = c(sum(mlb$short_season), sum(mlb$short_season == 0))),
  data.frame(variable = "Era", category = levels(mlb$era), count = as.vector(table(mlb$era)))
)
categorical$share <- ave(categorical$count, categorical$variable,
                         FUN = function(x) x / sum(x[seq_along(x)]))
categorical$share[categorical$category == "Missing (1994)"] <- NA
categorical$share[categorical$variable == "Made playoffs" & categorical$category != "Missing (1994)"] <-
  categorical$count[categorical$variable == "Made playoffs" & categorical$category != "Missing (1994)"] /
  sum(!is.na(mlb$made_playoffs))
categorical
write.csv(categorical, "output/table2_categorical.csv", row.names = FALSE)

# Payroll and winning by era
era_summary <- do.call(rbind, lapply(split(mlb, mlb$era), function(d) {
  top10 <- ave(-d$rel_payroll, d$season, FUN = rank) <= 10
  data.frame(era = as.character(d$era[1]), seasons = length(unique(d$season)),
             obs = nrow(d), sd_rel_payroll = sd(d$rel_payroll),
             corr = cor(d$rel_payroll, d$win_pct),
             slope = coef(lm(win_pct ~ rel_payroll, data = d))[2],
             playoff_rate_top10 = mean(d$made_playoffs[top10], na.rm = TRUE),
             playoff_rate_others = mean(d$made_playoffs[!top10], na.rm = TRUE),
             row.names = NULL)
}))
era_summary
write.csv(era_summary, "output/table3_era_summary.csv", row.names = FALSE)

# Season-level dataset (one row per season)
season_summary <- do.call(rbind, lapply(split(mlb, mlb$season), function(d) {
  data.frame(season = d$season[1], teams = nrow(d),
             avg_payroll_m = mean(d$payroll_m),
             corr_relpay_winpct = cor(d$rel_payroll, d$win_pct),
             slope_winpct_on_relpay = coef(lm(win_pct ~ rel_payroll, data = d))[2],
             payroll_cv = sd(d$payroll_m) / mean(d$payroll_m),
             max_min_ratio = max(d$payroll_m) / min(d$payroll_m),
             sd_win_pct = sd(d$win_pct),
             noll_scully = sd(d$win_pct) / (0.5 / sqrt(mean(d$G))),
             row.names = NULL)
}))
season_summary$trend10 <- (season_summary$season - 1988) / 10
round(season_summary, 3)
write.csv(season_summary, "output/mlb_season_summary_1988_2025.csv", row.names = FALSE)

# Correlation matrix of the regression variables
round(cor(mlb[, c("win_pct", "rel_payroll", "prior_win_pct", "metro_pop_m",
                  "shared_market")], use = "complete.obs"), 3)


# -----------------------------------------------------------------------------
# 10. Regression models
# -----------------------------------------------------------------------------
# All models use the 1,106 team-seasons with a value for last season's
# win % (the four expansion first seasons are dropped), so every column of
# the results table uses the same observations.
reg <- subset(mlb, !is.na(prior_win_pct))
nrow(reg)

# (1) Simple regression
m1 <- lm(win_pct ~ rel_payroll, data = reg)
# (2) Add controls
m2 <- lm(win_pct ~ rel_payroll + prior_win_pct + metro_pop_m + shared_market, data = reg)
# (3) Let the payroll slope differ by era (baseline era = 1988-94)
m3 <- lm(win_pct ~ rel_payroll * era + prior_win_pct + metro_pop_m + shared_market,
         data = reg)
# (4) Let the payroll slope change linearly over time
m4 <- lm(win_pct ~ rel_payroll * trend10 + prior_win_pct + metro_pop_m + shared_market,
         data = reg)
# (5) Linear probability model for making the playoffs, with era-specific
#     payroll slopes. Season dummies absorb the changing number of playoff
#     spots (4, 8, 10, 16 in 2020, 12). 1994 drops out (no postseason).
m5 <- lm(made_playoffs ~ rel_payroll + rel_payroll:era + prior_win_pct +
           metro_pop_m + shared_market + factor(season), data = reg)

summary(m1)
summary(m2)
summary(m3)
summary(m4)
summary(m5)$coefficients[!grepl("factor", rownames(summary(m5)$coefficients)), ]

tidy_lm <- function(model, name) {
  s <- summary(model)$coefficients
  data.frame(model = name, term = rownames(s), estimate = s[, 1],
             std_error = s[, 2], t_value = s[, 3], p_value = s[, 4], row.names = NULL)
}
fit_lm <- function(model, name) {
  s <- summary(model)
  data.frame(model = name, n = nobs(model), r2 = s$r.squared,
             adj_r2 = s$adj.r.squared, f_stat = s$fstatistic[1],
             resid_se = s$sigma, row.names = NULL)
}


# -----------------------------------------------------------------------------
# 11. Era-specific payroll slopes and hypothesis tests
# -----------------------------------------------------------------------------
# Slope in era e = coefficient on rel_payroll + coefficient on rel_payroll:era_e
era_slopes <- function(model, vc = vcov(model)) {
  b <- coef(model)
  out <- lapply(levels(reg$era), function(e) {
    terms <- c("rel_payroll", if (e != "1988-94") paste0("rel_payroll:era", e))
    w <- setNames(rep(1, length(terms)), terms)
    est <- sum(b[terms])
    se  <- sqrt(as.numeric(t(w) %*% vc[terms, terms] %*% w))
    data.frame(era = e, slope = est, se = se, t = est / se,
               ci_low = est - qt(0.975, model$df.residual) * se,
               ci_high = est + qt(0.975, model$df.residual) * se,
               wins = est * 162, wins_ci_low = (est - qt(0.975, model$df.residual) * se) * 162,
               wins_ci_high = (est + qt(0.975, model$df.residual) * se) * 162)
  })
  do.call(rbind, out)
}
slopes_m3 <- era_slopes(m3)
slopes_m3
slopes_m5 <- era_slopes(m5)
slopes_m5

# Test 1: H0: the payroll slope is the same in all five eras
m3_equal <- lm(win_pct ~ rel_payroll + era + prior_win_pct + metro_pop_m + shared_market,
               data = reg)
f_all <- anova(m3_equal, m3)
f_all

# Test 2: H0: the slope is the same in the four eras since 1995
#         (only the 1988-94 era is allowed to differ)
reg$pre1995 <- as.integer(reg$era == "1988-94")
m3_post95 <- lm(win_pct ~ rel_payroll + rel_payroll:pre1995 + era + prior_win_pct +
                  metro_pop_m + shared_market, data = reg)
f_post95 <- anova(m3_post95, m3)
f_post95

# Test 3: H0: the 2022-25 slope equals the 2012-21 slope ("has money
#         started buying more wins recently?")
b3 <- coef(m3); V3 <- vcov(m3)
k <- c("rel_payroll:era2022-25", "rel_payroll:era2012-21")
diff_recent <- unname(b3[k[1]] - b3[k[2]])
se_recent <- sqrt(V3[k[1], k[1]] + V3[k[2], k[2]] - 2 * V3[k[1], k[2]])
t_recent <- diff_recent / se_recent
p_recent <- 2 * pt(-abs(t_recent), m3$df.residual)
c(diff = diff_recent, se = se_recent, t = t_recent, p = p_recent)

# Test 4: H0: no linear trend in the payroll slope (Model 4)
summary(m4)$coefficients["rel_payroll:trend10", ]
confint(m4)["rel_payroll:trend10", ]

# 95% confidence intervals for the main models
confint(m2)
confint(m4)

tests <- data.frame(
  test = c("All five era slopes equal (F)", "Four post-1995 era slopes equal (F)",
           "2022-25 slope = 2012-21 slope (t)", "No linear trend in slope (t)"),
  statistic = c(f_all$F[2], f_post95$F[2], t_recent,
                summary(m4)$coefficients["rel_payroll:trend10", "t value"]),
  df = c(paste(f_all$Df[2], f_all$Res.Df[2], sep = ", "),
         paste(f_post95$Df[2], f_post95$Res.Df[2], sep = ", "),
         m3$df.residual, m4$df.residual),
  p_value = c(f_all$`Pr(>F)`[2], f_post95$`Pr(>F)`[2], p_recent,
              summary(m4)$coefficients["rel_payroll:trend10", "Pr(>|t|)"])
)
tests
write.csv(tests, "output/hypothesis_tests.csv", row.names = FALSE)

# Economic magnitudes
coef(m1)["rel_payroll"] * 162            # wins per +1.0 relative payroll, Model 1
coef(m2)["rel_payroll"] * 162            # wins per +1.0 relative payroll, Model 2
coef(m2)["rel_payroll"] * 162 * sd(reg$rel_payroll)   # wins per 1 SD
coef(m2)["prior_win_pct"]                # persistence of last season's record
coef(m2)["prior_win_pct"] * sd(reg$prior_win_pct) * 162
coef(m4)["rel_payroll:trend10"] * 162    # change in wins-per-unit per decade
# Payroll effect in 1988 and 2025 implied by Model 4 (in wins)
(coef(m4)["rel_payroll"] + coef(m4)["rel_payroll:trend10"] * c(0, 3.7)) * 162


# -----------------------------------------------------------------------------
# 12. Robustness checks
# -----------------------------------------------------------------------------
cl <- function(model) vcovCL(model, cluster = ~franchID)

# (a) Standard errors clustered by franchise
ct3 <- coeftest(m3, vcov = cl(m3))
ct4 <- coeftest(m4, vcov = cl(m4))
ct3
ct4
wald_all_cl <- waldtest(m3, m3_equal, vcov = cl(m3), test = "F")
wald_all_cl
slopes_m3_cl <- era_slopes(m3, cl(m3))
slopes_m3_cl

# (b) Drop the shortened seasons (1994, 1995, 2020)
m3_full <- update(m3, data = subset(reg, short_season == 0))
m4_full <- update(m4, data = subset(reg, short_season == 0))
# (c) Payroll-source control: let the payroll slope shift when the source
#     switches to Spotrac (2017-2025)
m4_src <- lm(win_pct ~ rel_payroll * trend10 + rel_payroll * spotrac + prior_win_pct +
               metro_pop_m + shared_market, data = reg)
summary(m4_src)
# (d) Team (franchise) fixed effects. Metro population and shared market are
#     (almost) constant within a franchise, so they are absorbed and dropped.
m3_fe <- lm(win_pct ~ rel_payroll * era + prior_win_pct + factor(franchID), data = reg)
m4_fe <- lm(win_pct ~ rel_payroll * trend10 + prior_win_pct + factor(franchID), data = reg)
# (e) Drop the team-season with incomplete salary records (1991 Montreal)
m4_flag <- update(m4, data = subset(reg, flag_incomplete_salary == 0))

robust <- rbind(
  data.frame(check = "Baseline (conventional SEs)",
             trend_coef = coef(m4)["rel_payroll:trend10"],
             trend_se = summary(m4)$coefficients["rel_payroll:trend10", 2],
             trend_p = summary(m4)$coefficients["rel_payroll:trend10", 4],
             equal_slopes_p = f_all$`Pr(>F)`[2], n = nobs(m4)),
  data.frame(check = "(a) SEs clustered by franchise",
             trend_coef = ct4["rel_payroll:trend10", 1], trend_se = ct4["rel_payroll:trend10", 2],
             trend_p = ct4["rel_payroll:trend10", 4],
             equal_slopes_p = wald_all_cl$`Pr(>F)`[2], n = nobs(m4)),
  data.frame(check = "(b) Drop 1994, 1995, 2020",
             trend_coef = coef(m4_full)["rel_payroll:trend10"],
             trend_se = summary(m4_full)$coefficients["rel_payroll:trend10", 2],
             trend_p = summary(m4_full)$coefficients["rel_payroll:trend10", 4],
             equal_slopes_p = anova(update(m3_equal, data = subset(reg, short_season == 0)),
                                    m3_full)$`Pr(>F)`[2], n = nobs(m4_full)),
  data.frame(check = "(c) Payroll-source control",
             trend_coef = coef(m4_src)["rel_payroll:trend10"],
             trend_se = summary(m4_src)$coefficients["rel_payroll:trend10", 2],
             trend_p = summary(m4_src)$coefficients["rel_payroll:trend10", 4],
             equal_slopes_p = NA, n = nobs(m4_src)),
  data.frame(check = "(d) Franchise fixed effects",
             trend_coef = coef(m4_fe)["rel_payroll:trend10"],
             trend_se = summary(m4_fe)$coefficients["rel_payroll:trend10", 2],
             trend_p = summary(m4_fe)$coefficients["rel_payroll:trend10", 4],
             equal_slopes_p = anova(update(m3_equal, . ~ . - metro_pop_m - shared_market +
                                             factor(franchID)), m3_fe)$`Pr(>F)`[2],
             n = nobs(m4_fe)),
  data.frame(check = "(e) Drop incomplete salary record",
             trend_coef = coef(m4_flag)["rel_payroll:trend10"],
             trend_se = summary(m4_flag)$coefficients["rel_payroll:trend10", 2],
             trend_p = summary(m4_flag)$coefficients["rel_payroll:trend10", 4],
             equal_slopes_p = NA, n = nobs(m4_flag))
)
rownames(robust) <- NULL
robust
write.csv(robust, "output/robustness_checks.csv", row.names = FALSE)

# Payroll-source coefficients from (c)
summary(m4_src)$coefficients[c("spotrac", "rel_payroll:spotrac"), ]

# Era slopes under the robustness checks (used in the text)
era_slopes(m3_full)
era_slopes(m3_fe)


# -----------------------------------------------------------------------------
# 13. Additional analyses (exploratory; not reported in the first draft)
# -----------------------------------------------------------------------------
# (a) Payroll concentration, 1988-2016: does putting more of the payroll into
#     one player help or hurt, holding total payroll fixed?
m6 <- lm(win_pct ~ rel_payroll + top_player_share + prior_win_pct + metro_pop_m +
           shared_market, data = subset(reg, season <= 2016))
summary(m6)
# Effect of a 10-percentage-point higher top-player share, in wins
coef(m6)["top_player_share"] * 0.10 * 162

# (b) Season-level regressions (38 seasons)
s1 <- lm(slope_winpct_on_relpay ~ trend10, data = season_summary)
s2 <- lm(noll_scully ~ payroll_cv, data = season_summary)
summary(s1)
summary(s2)

models <- list("(1)" = m1, "(2)" = m2, "(3)" = m3, "(4)" = m4, "(5) LPM" = m5,
               "(6) Concentration" = m6, "S1" = s1, "S2" = s2)
coefs <- do.call(rbind, Map(tidy_lm, models, names(models)))
fits  <- do.call(rbind, Map(fit_lm,  models, names(models)))
write.csv(coefs, "output/regression_coefficients.csv", row.names = FALSE)
write.csv(fits,  "output/regression_fit.csv", row.names = FALSE)
write.csv(rbind(cbind(model = "(3)", slopes_m3), cbind(model = "(3) clustered", slopes_m3_cl),
                cbind(model = "(5) LPM", slopes_m5)),
          "output/era_slopes.csv", row.names = FALSE)
fits


# -----------------------------------------------------------------------------
# 14. Figures
# -----------------------------------------------------------------------------
era_breaks <- c(1987.5, 1994.5, 2002.5, 2011.5, 2021.5, 2025.5)
era_mid    <- (head(era_breaks, -1) + tail(era_breaks, -1)) / 2
shade_eras <- function(ylim) {
  for (i in c(1, 3, 5)) rect(era_breaks[i], ylim[1], era_breaks[i + 1], ylim[2],
                             col = "#F1F1EE", border = NA)
}

# Figure 1: payroll-win correlation each season, with the pooled era value
png("output/figure1_corr_by_season.png", width = 2100, height = 1100, res = 250)
par(mar = c(4, 4.5, 2.2, 1))
yl <- c(0, 0.75)
plot(season_summary$season, season_summary$corr_relpay_winpct, type = "n", ylim = yl,
     xlab = "Season", ylab = "Correlation: relative payroll vs. win %", las = 1, bty = "l")
shade_eras(yl)
text(era_mid, 0.73, levels(mlb$era), cex = 0.75, col = "grey35")
lines(season_summary$season, season_summary$corr_relpay_winpct, col = "#1F4E79", lwd = 2)
points(season_summary$season, season_summary$corr_relpay_winpct, col = "#1F4E79", pch = 16, cex = 0.8)
segments(head(era_breaks, -1), era_summary$corr, tail(era_breaks, -1), era_summary$corr,
         col = "#C55A11", lwd = 3)
abline(v = 2016.5, lty = 3, col = "grey40")
text(2016.6, 0.05, "payroll source\nswitches", adj = 0, cex = 0.65, col = "grey30")
legend("top", inset = c(0, -0.13), xpd = TRUE, horiz = TRUE, bty = "n", cex = 0.8,
       lwd = c(2, 3), pch = c(16, NA), col = c("#1F4E79", "#C55A11"),
       legend = c("Single season", "Era (pooled)"))
dev.off()

# Figure 2: estimated payroll slope by era (Model 3), in wins per 162 games
png("output/figure2_era_slopes.png", width = 2100, height = 1100, res = 250)
par(mar = c(4, 4.5, 1.5, 1))
x <- seq_len(nrow(slopes_m3))
plot(x, slopes_m3$wins, ylim = range(c(0, slopes_m3$wins_ci_low, slopes_m3$wins_ci_high)),
     xlim = c(0.5, 5.5), xaxt = "n", pch = 16, cex = 1.4, col = "#1F4E79", las = 1, bty = "l",
     xlab = "Era", ylab = "Extra wins per +1.0 relative payroll")
axis(1, at = x, labels = slopes_m3$era)
abline(h = 0, col = "grey60")
arrows(x, slopes_m3$wins_ci_low, x, slopes_m3$wins_ci_high, angle = 90, code = 3,
       length = 0.06, col = "#1F4E79", lwd = 2)
dev.off()

# Extra figure: payroll inequality and competitive balance over time
# (exploratory; not reported in the first draft)
png("output/figure3_inequality_balance.png", width = 2100, height = 1400, res = 250)
par(mfrow = c(2, 1), mar = c(2.5, 4.5, 1.2, 1), oma = c(1.5, 0, 0, 0))
yl <- c(0, 0.55)
plot(season_summary$season, season_summary$payroll_cv, type = "n", ylim = yl, las = 1,
     bty = "l", xlab = "", ylab = "Payroll coef. of variation")
shade_eras(yl)
lines(season_summary$season, season_summary$payroll_cv, col = "#1F4E79", lwd = 2)
points(season_summary$season, season_summary$payroll_cv, col = "#1F4E79", pch = 16, cex = 0.7)
yl <- c(1, 2.7)
plot(season_summary$season, season_summary$noll_scully, type = "n", ylim = yl, las = 1,
     bty = "l", xlab = "", ylab = "Noll-Scully ratio")
shade_eras(yl)
abline(h = 1, lty = 3, col = "grey50")
lines(season_summary$season, season_summary$noll_scully, col = "#C55A11", lwd = 2)
points(season_summary$season, season_summary$noll_scully, col = "#C55A11", pch = 16, cex = 0.7)
mtext("Season", side = 1, outer = TRUE, line = 0.3)
dev.off()

cat("\nDone. Analysis datasets, tables, and figures are in the 'output' folder.\n")
