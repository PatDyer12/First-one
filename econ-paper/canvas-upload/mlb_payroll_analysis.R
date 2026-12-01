# =============================================================================
# Does Money Buy Wins? MLB Payrolls and the Salary Cap Debate, 2006-2025
# Econometrics term project: R code for the first draft
#
# HOW TO RUN
#   1. Put this script in the same folder as the three data files:
#        mlb_payroll_2005_2025.csv    (Cot's Baseball Contracts)
#        mlb_standings_2005_2025.csv  (MLB Stats API)
#        mlb_team_markets.csv         (U.S. Census Bureau / Statistics Canada)
#   2. In RStudio: Session > Set Working Directory > To Source File Location
#   3. Run the whole script. Tables and figures are saved to an "output" folder.
#
# PACKAGES
#   Base R does almost everything. Two packages are used only for the
#   cluster-robust standard errors in the robustness check (Section 7):
#     install.packages(c("sandwich", "lmtest"))
# =============================================================================

library(sandwich)  # vcovCL(): standard errors clustered by team
library(lmtest)    # coeftest(): t-tests using those standard errors

dir.create("output", showWarnings = FALSE)


# -----------------------------------------------------------------------------
# 1. Import the data
# -----------------------------------------------------------------------------
payroll   <- read.csv("mlb_payroll_2005_2025.csv")
standings <- read.csv("mlb_standings_2005_2025.csv")
markets   <- read.csv("mlb_team_markets.csv")

str(payroll)
str(standings)
str(markets)


# -----------------------------------------------------------------------------
# 2. Merge the datasets
# -----------------------------------------------------------------------------
# Payroll and standings share the same key: season + MLB team id.
mlb <- merge(standings, payroll, by = c("season", "team_id"))
stopifnot(nrow(mlb) == 630)  # 30 teams x 21 seasons (2005-2025)

# Market size is attached by team and season range, because the Athletics
# moved from Oakland to Sacramento in 2025 (which also leaves the Giants as
# the only team in the San Francisco Bay Area metro in 2025).
mlb$metro_population   <- NA
mlb$mlb_teams_in_metro <- NA
for (i in seq_len(nrow(markets))) {
  rows <- mlb$team == markets$team[i] &
          mlb$season >= markets$first_season[i] &
          mlb$season <= markets$last_season[i]
  mlb$metro_population[rows]   <- markets$metro_population[i]
  mlb$mlb_teams_in_metro[rows] <- markets$mlb_teams_in_metro[i]
}
stopifnot(!any(is.na(mlb$metro_population)))


# -----------------------------------------------------------------------------
# 3. Construct the variables
# -----------------------------------------------------------------------------
# Dependent variable: regular-season winning percentage.
# (Win % rather than wins because 2020 was a 60-game season.)
mlb$win_pct <- mlb$wins / mlb$games

# Payroll in millions of dollars (nominal).
mlb$payroll_m <- mlb$opening_day_payroll / 1e6

# Relative payroll = team payroll / league-average payroll in the same season.
# 1.0 = an average spender, 2.0 = twice the league average. Dividing by the
# same-season average removes salary inflation and the prorated 2020 payrolls.
mlb$league_avg_payroll <- ave(mlb$opening_day_payroll, mlb$season, FUN = mean)
mlb$rel_payroll <- mlb$opening_day_payroll / mlb$league_avg_payroll

# Market size = metro population per MLB team, in millions.
# Teams that share a metro (NY, LA, Chicago, SF Bay Area) split it.
mlb$market_pop <- mlb$metro_population / mlb$mlb_teams_in_metro / 1e6

# Last season's winning percentage (lagged dependent variable).
mlb <- mlb[order(mlb$team_id, mlb$season), ]
mlb$lag_win_pct <- ave(mlb$win_pct, mlb$team_id,
                       FUN = function(x) c(NA, head(x, -1)))

# Era dummy: 1 for 2016-2025 (the second half of the sample), 0 for 2006-2015.
mlb$recent <- as.integer(mlb$season >= 2016)

# Regression sample: the 20 seasons 2006-2025.
# 2005 was kept only so that 2006 has a value for last season's win %.
df <- subset(mlb, season >= 2006 & season <= 2025)
nrow(df)                     # 600 team-seasons
sum(complete.cases(df[, c("win_pct", "rel_payroll", "market_pop", "lag_win_pct")]))

write.csv(df, "output/mlb_analysis_sample.csv", row.names = FALSE)


# -----------------------------------------------------------------------------
# 4. Summary statistics (Table 1)
# -----------------------------------------------------------------------------
summ <- function(x) c(N = sum(!is.na(x)), Mean = mean(x, na.rm = TRUE),
                      SD = sd(x, na.rm = TRUE), Min = min(x, na.rm = TRUE),
                      Max = max(x, na.rm = TRUE))
table1 <- rbind(
  "Winning percentage"                    = summ(df$win_pct),
  "Wins (per 162 games)"                  = summ(df$win_pct * 162),
  "Opening-day payroll ($ millions)"      = summ(df$payroll_m),
  "Relative payroll (team / league avg.)" = summ(df$rel_payroll),
  "Market population per team (millions)" = summ(df$market_pop),
  "Last season's winning percentage"      = summ(df$lag_win_pct),
  "Made playoffs (1 = yes)"               = summ(df$made_playoffs),
  "Recent era, 2016-2025 (1 = yes)"       = summ(df$recent)
)
round(table1, 3)
write.csv(round(table1, 4), "output/table1_summary_stats.csv")

# Playoff and era proportions (categorical variables)
table(df$made_playoffs)
prop.table(table(df$made_playoffs))
table(df$recent)

# Payroll growth and inequality by season (used in Figure 1 and the text)
by_season <- do.call(rbind, lapply(split(df, df$season), function(d) {
  top5 <- d[order(-d$opening_day_payroll), ][1:5, ]
  bot5 <- d[order(d$opening_day_payroll), ][1:5, ]
  data.frame(
    season         = d$season[1],
    avg_payroll_m  = mean(d$payroll_m),
    min_payroll_m  = min(d$payroll_m),
    max_payroll_m  = max(d$payroll_m),
    max_min_ratio  = max(d$payroll_m) / min(d$payroll_m),
    cv_payroll     = sd(d$payroll_m) / mean(d$payroll_m),
    corr_pay_win   = cor(d$rel_payroll, d$win_pct),
    top5_wins_162  = mean(top5$win_pct) * 162,
    bot5_wins_162  = mean(bot5$win_pct) * 162
  )
}))
round(by_season, 3)
write.csv(round(by_season, 4), "output/payroll_by_season.csv", row.names = FALSE)

# MLB's claim: top-5 payroll teams average about 89 wins, bottom-5 about 74.
# Our 2006-2025 version of the same comparison:
colMeans(by_season[, c("top5_wins_162", "bot5_wins_162")])

# Correlation between relative payroll and win %, first vs. second decade
cor(df$rel_payroll[df$recent == 0], df$win_pct[df$recent == 0])
cor(df$rel_payroll[df$recent == 1], df$win_pct[df$recent == 1])

# Correlation matrix of the regression variables (checks for multicollinearity)
corr_vars <- c("win_pct", "rel_payroll", "market_pop", "lag_win_pct")
corr_matrix <- cor(df[, corr_vars])
round(corr_matrix, 3)
write.csv(round(corr_matrix, 4), "output/correlation_matrix.csv")


# -----------------------------------------------------------------------------
# 5. Regression models (Table 2 and Table 3)
# -----------------------------------------------------------------------------
# (1) Simple regression
m1 <- lm(win_pct ~ rel_payroll, data = df)
# (2) Add market size
m2 <- lm(win_pct ~ rel_payroll + market_pop, data = df)
# (3) Add last season's win % -- main specification
m3 <- lm(win_pct ~ rel_payroll + market_pop + lag_win_pct, data = df)
# (4) Let the payroll effect differ between 2006-2015 and 2016-2025
m4 <- lm(win_pct ~ rel_payroll * recent + market_pop + lag_win_pct, data = df)

summary(m1)
summary(m2)
summary(m3)
summary(m4)

# Market size channel: does market size predict winning on its own, and do
# bigger markets spend more?
m_market     <- lm(win_pct ~ market_pop, data = df)
m_pay_market <- lm(rel_payroll ~ market_pop, data = df)
summary(m_market)
summary(m_pay_market)

# (5) Linear probability model for making the playoffs. Season dummies absorb
#     changes in the number of playoff spots (8, 10, 16 in 2020, then 12).
m5 <- lm(made_playoffs ~ rel_payroll + market_pop + lag_win_pct + factor(season),
         data = df)
summary(m5)

# Helper to save coefficients and fit statistics
tidy_lm <- function(model, name) {
  s <- summary(model)$coefficients
  data.frame(model = name, term = rownames(s), estimate = s[, 1],
             std_error = s[, 2], t_value = s[, 3], p_value = s[, 4],
             row.names = NULL)
}
fit_lm <- function(model, name) {
  s <- summary(model)
  data.frame(model = name, n = nobs(model), r2 = s$r.squared,
             adj_r2 = s$adj.r.squared, f_stat = s$fstatistic[1],
             resid_se = s$sigma, row.names = NULL)
}
models <- list("(1)" = m1, "(2)" = m2, "(3)" = m3, "(4)" = m4, "(5) LPM" = m5,
               "Market only" = m_market, "Payroll on market" = m_pay_market)
coefs <- do.call(rbind, Map(tidy_lm, models, names(models)))
fits  <- do.call(rbind, Map(fit_lm,  models, names(models)))
write.csv(coefs, "output/regression_coefficients.csv", row.names = FALSE)
write.csv(fits,  "output/regression_fit.csv", row.names = FALSE)
fits


# -----------------------------------------------------------------------------
# 6. Hypothesis tests and economic magnitudes
# -----------------------------------------------------------------------------
# t-tests: H0: coefficient = 0 vs. H1: coefficient != 0 are in summary(m3)
# and summary(m4) above. 95% confidence intervals:
confint(m3, level = 0.95)
confint(m4, level = 0.95)

# F-test: do the era terms (recent and rel_payroll:recent) jointly matter?
# H0: beta_recent = 0 and beta_interaction = 0
anova(m3, m4)

# Payroll effect in the recent era = beta_rel_payroll + beta_interaction
b4 <- coef(m4)
V4 <- vcov(m4)
recent_effect <- b4["rel_payroll"] + b4["rel_payroll:recent"]
recent_se <- sqrt(V4["rel_payroll", "rel_payroll"] +
                  V4["rel_payroll:recent", "rel_payroll:recent"] +
                  2 * V4["rel_payroll", "rel_payroll:recent"])
c(effect = recent_effect, se = recent_se, t = recent_effect / recent_se)

# Translate the main payroll coefficient into wins and dollars
b3 <- coef(m3)["rel_payroll"]
wins_per_unit <- b3 * 162                 # wins from +1.0 relative payroll
wins_per_unit
wins_per_unit / 10                        # wins from +0.10 relative payroll
avg_2025 <- mean(df$payroll_m[df$season == 2025])
avg_2025                                  # league-average payroll in 2025 ($M)
avg_2025 / wins_per_unit                  # implied $M per extra win in 2025
# Effect of a one-standard-deviation increase in relative payroll, in wins
sd(df$rel_payroll) * wins_per_unit
# Market size: wins from 1 million more people per team
coef(m3)["market_pop"] * 162

# Standardized comparison: how many wins does a 1-SD change in each regressor
# move? (helps compare payroll with last season's record)
sapply(c("rel_payroll", "market_pop", "lag_win_pct"),
       function(v) coef(m3)[v] * sd(df[[v]], na.rm = TRUE) * 162)


# -----------------------------------------------------------------------------
# 7. Robustness checks (Table 4)
# -----------------------------------------------------------------------------
# (a) Standard errors clustered by team (the same 30 teams appear 20 times,
#     so errors for the same team are likely correlated over time)
ct3 <- coeftest(m3, vcov = vcovCL(m3, cluster = ~team_id))
ct4 <- coeftest(m4, vcov = vcovCL(m4, cluster = ~team_id))
ct3
ct4

# (b) Drop the 60-game 2020 season and 2021 (whose lagged win % is from 2020)
m3_no2020 <- lm(win_pct ~ rel_payroll + market_pop + lag_win_pct,
                data = subset(df, !season %in% c(2020, 2021)))
summary(m3_no2020)

# (c) Unadjusted metro population instead of population per team
m3_metro <- lm(win_pct ~ rel_payroll + I(metro_population / 1e6) + lag_win_pct,
               data = df)
summary(m3_metro)

# (d) Season dummies added to the main model
m3_fe <- lm(win_pct ~ rel_payroll + market_pop + lag_win_pct + factor(season),
            data = df)
summary(m3_fe)$coefficients[2:4, ]

robust <- rbind(
  data.frame(check = "(a) Model 3, team-clustered SE", term = rownames(ct3),
             estimate = ct3[, 1], std_error = ct3[, 2], p_value = ct3[, 4]),
  data.frame(check = "(a) Model 4, team-clustered SE", term = rownames(ct4),
             estimate = ct4[, 1], std_error = ct4[, 2], p_value = ct4[, 4]),
  data.frame(check = "(b) Model 3 without 2020-2021", tidy_lm(m3_no2020, "")[, c(2, 3, 4, 6)]),
  data.frame(check = "(c) Model 3 with total metro pop.", tidy_lm(m3_metro, "")[, c(2, 3, 4, 6)]),
  data.frame(check = "(d) Model 3 with season dummies",
             tidy_lm(m3_fe, "")[2:4, c(2, 3, 4, 6)])
)
rownames(robust) <- NULL
robust
write.csv(robust, "output/robustness_checks.csv", row.names = FALSE)
write.csv(rbind(fit_lm(m3_no2020, "(b)"), fit_lm(m3_metro, "(c)"), fit_lm(m3_fe, "(d)")),
          "output/robustness_fit.csv", row.names = FALSE)


# -----------------------------------------------------------------------------
# 8. Figures
# -----------------------------------------------------------------------------
# Figure 1: league-average payroll and the range from lowest to highest
png("output/figure1_payroll_trends.png", width = 2000, height = 1100, res = 250)
par(mar = c(4, 4.5, 1.5, 1))
plot(by_season$season, by_season$max_payroll_m, type = "n",
     ylim = c(0, max(by_season$max_payroll_m) * 1.05),
     xlab = "Season", ylab = "Opening-day payroll ($ millions)", las = 1,
     bty = "l")
polygon(c(by_season$season, rev(by_season$season)),
        c(by_season$max_payroll_m, rev(by_season$min_payroll_m)),
        col = "#DCE6F2", border = NA)
lines(by_season$season, by_season$max_payroll_m, col = "#1F4E79", lwd = 2)
lines(by_season$season, by_season$avg_payroll_m, col = "#000000", lwd = 2.5)
lines(by_season$season, by_season$min_payroll_m, col = "#C55A11", lwd = 2)
legend("topleft", bty = "n",
       legend = c("Highest payroll", "League average", "Lowest payroll"),
       col = c("#1F4E79", "#000000", "#C55A11"), lwd = c(2, 2.5, 2))
dev.off()

# Figure 2: winning percentage vs. relative payroll, by era
png("output/figure2_scatter.png", width = 2000, height = 1300, res = 250)
par(mar = c(4, 4.5, 1.5, 1))
era_col <- ifelse(df$recent == 1, "#C55A11", "#1F4E79")
plot(df$rel_payroll, df$win_pct, pch = 16, cex = 0.7,
     col = adjustcolor(era_col, alpha.f = 0.55), las = 1, bty = "l",
     xlab = "Relative payroll (team payroll / league average)",
     ylab = "Winning percentage")
abline(h = 0.5, col = "grey70", lty = 3)
early_fit  <- lm(win_pct ~ rel_payroll, data = subset(df, recent == 0))
recent_fit <- lm(win_pct ~ rel_payroll, data = subset(df, recent == 1))
abline(early_fit,  col = "#1F4E79", lwd = 2.5)
abline(recent_fit, col = "#C55A11", lwd = 2.5)
legend("bottomright", bty = "n", pch = 16, lwd = 2.5,
       col = c("#1F4E79", "#C55A11"),
       legend = c("2006-2015", "2016-2025"))
dev.off()

# Figure 3: correlation between relative payroll and win % in each season
png("output/figure3_corr_by_season.png", width = 2000, height = 1000, res = 250)
par(mar = c(4, 4.5, 1.5, 1))
barplot(by_season$corr_pay_win, names.arg = by_season$season, las = 2,
        col = ifelse(by_season$season >= 2016, "#C55A11", "#1F4E79"),
        border = NA, ylim = c(0, 0.7),
        ylab = "Correlation (payroll, win %)")
abline(h = 0)
dev.off()

cat("\nDone. Tables and figures are in the 'output' folder.\n")
