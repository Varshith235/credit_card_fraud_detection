/* JS Functionality - AegisML Credit Card Fraud Detection (Updated Premium Features) */

// Global Variables
let lastPrediction = null;
let historyPage = 0;
const historyLimit = 10;
let charts = {};
let isAdminUnlocked = false;

// On DOM Loaded
document.addEventListener("DOMContentLoaded", function () {
    // Nav Navigation Link Click Listeners
    const navLinks = document.querySelectorAll("#sidebar .nav-link");
    navLinks.forEach(link => {
        link.addEventListener("click", function (e) {
            e.preventDefault();
            const targetSection = this.getAttribute("data-section");
            switchSection(targetSection);
        });
    });

    // Slider Risk Score dynamic text
    const riskSlider = document.getElementById("customer_risk_score");
    const riskValue = document.getElementById("risk-value");
    if (riskSlider && riskValue) {
        riskSlider.addEventListener("input", function () {
            riskValue.textContent = this.value;
        });
    }

    // Prediction Form Submission
    const predictionForm = document.getElementById("prediction-form");
    if (predictionForm) {
        predictionForm.addEventListener("submit", function (e) {
            e.preventDefault();
            handlePredictionSubmit();
        });
    }

    // PDF Report Export Buttons
    const btnPdfExport2 = document.getElementById("btn-pdf-export-2");
    if (btnPdfExport2) {
        btnPdfExport2.addEventListener("click", function () {
            if (lastPrediction) exportSinglePDF(lastPrediction);
        });
    }

    const btnPdfExportModal = document.getElementById("btn-pdf-export-modal");
    if (btnPdfExportModal) {
        btnPdfExportModal.addEventListener("click", function () {
            if (lastPrediction) {
                exportSinglePDF(lastPrediction);
                // Close modal
                const modalEl = document.getElementById("fraudAlertModal");
                const modalInstance = bootstrap.Modal.getInstance(modalEl);
                if (modalInstance) modalInstance.hide();
            }
        });
    }

    // Search and filters for history
    const historySearch = document.getElementById("history-search");
    const historyFilterClass = document.getElementById("history-filter-class");
    if (historySearch) {
        historySearch.addEventListener("input", debounce(() => fetchHistory(true), 300));
    }
    if (historyFilterClass) {
        historyFilterClass.addEventListener("change", () => fetchHistory(true));
    }

    // Dynamic Card Number Profile checker
    const cardInput = document.getElementById("card_number");
    if (cardInput) {
        cardInput.addEventListener("input", debounce(function() {
            const cardNum = this.value.trim();
            const profileBox = document.getElementById("card-profile-box");
            if (cardNum.length >= 8) {
                fetch(`/api/card/${encodeURIComponent(cardNum)}`)
                .then(res => res.json())
                .then(profile => {
                    document.getElementById("cp-count").textContent = profile.total_transactions;
                    document.getElementById("cp-avg").textContent = `$${profile.avg_amount.toFixed(2)}`;
                    document.getElementById("cp-frauds").textContent = profile.total_frauds;
                    
                    const riskEl = document.getElementById("cp-risk");
                    riskEl.textContent = profile.risk_profile;
                    if (profile.risk_profile === "High Risk") {
                        riskEl.className = "fw-bold text-red";
                    } else if (profile.risk_profile === "Moderate Risk") {
                        riskEl.className = "fw-bold text-warning";
                    } else {
                        riskEl.className = "fw-bold text-green";
                    }
                    profileBox.classList.remove("d-none");
                })
                .catch(err => console.error(err));
            } else {
                profileBox.classList.add("d-none");
            }
        }, 300));
    }

    // Theme Toggle Handler
    setupThemeToggle();

    // Setup Drag-and-drop csv area
    setupDragDropArea();

    // Run home stats animated counters
    runAnimatedCounters();

    // Initial loads
    fetchMetricsAndRenderCharts();
    fetchHistory(true);
});

// Theme Toggle
function setupThemeToggle() {
    const themeToggle = document.getElementById("theme-toggle");
    const themeIcon = document.getElementById("theme-icon");
    if (!themeToggle) return;

    themeToggle.addEventListener("click", function () {
        const currentTheme = document.documentElement.getAttribute("data-theme");
        if (currentTheme === "dark") {
            document.documentElement.setAttribute("data-theme", "light");
            themeIcon.className = "fa-solid fa-moon";
        } else {
            document.documentElement.setAttribute("data-theme", "dark");
            themeIcon.className = "fa-solid fa-sun";
        }
        // Refresh charts to capture updated color variables
        fetchMetricsAndRenderCharts();
    });
}

// Animated counters on page load
function runAnimatedCounters() {
    const counters = document.querySelectorAll(".count-up");
    counters.forEach(counter => {
        const target = parseInt(counter.getAttribute("data-target")) || 0;
        let count = 0;
        const step = Math.max(Math.floor(target / 80), 1);
        const timer = setInterval(() => {
            count += step;
            if (count >= target) {
                counter.textContent = target.toLocaleString();
                clearInterval(timer);
            } else {
                counter.textContent = count.toLocaleString();
            }
        }, 15);
    });

    const floatCounters = document.querySelectorAll(".count-up-float");
    floatCounters.forEach(counter => {
        const target = parseFloat(counter.getAttribute("data-target")) || 0.0;
        let count = 0.0;
        const timer = setInterval(() => {
            count += 1.2;
            if (count >= target) {
                counter.textContent = target.toFixed(1) + "%";
                clearInterval(timer);
            } else {
                counter.textContent = count.toFixed(1) + "%";
            }
        }, 15);
    });
}

// Section Switcher (SPA Navigation)
function switchSection(sectionId) {
    // Update active nav link
    const navLinks = document.querySelectorAll("#sidebar .nav-link");
    navLinks.forEach(link => {
        if (link.getAttribute("data-section") === sectionId) {
            link.classList.add("active");
        } else {
            link.classList.remove("active");
        }
    });

    // Hide all sections
    const sections = document.querySelectorAll(".app-section");
    sections.forEach(section => {
        section.classList.add("d-none");
    });

    // Show selected section
    const targetSection = document.getElementById(`${sectionId}-section`);
    if (targetSection) {
        targetSection.classList.remove("d-none");
        targetSection.classList.add("fade-in");
    }

    // Collapse sidebar on mobile if open
    const sidebar = document.getElementById("sidebar");
    if (sidebar && sidebar.classList.contains("show")) {
        const bsCollapse = bootstrap.Collapse.getInstance(sidebar);
        if (bsCollapse) bsCollapse.hide();
    }

    // Refresh charts or databases
    if (sectionId === 'dashboard') {
        fetchMetricsAndRenderCharts();
    } else if (sectionId === 'admin') {
        fetchHistory(true);
    }
}

// Prediction Submission Handler with Loading Scanner Animation
function handlePredictionSubmit() {
    const cardNumber = document.getElementById("card_number").value.trim() || "N/A";
    const amount = parseFloat(document.getElementById("amount").value);
    const timeOfDay = parseInt(document.getElementById("time_of_day").value);
    const merchantCategory = document.getElementById("merchant_category").value;
    const transactionType = document.getElementById("transaction_type").value;
    
    // Risk score optional override
    const riskSlider = document.getElementById("customer_risk_score");
    const customerRiskScore = (riskSlider && riskSlider.value !== "50") ? parseFloat(riskSlider.value) : "";

    // Validation
    if (isNaN(amount) || amount <= 0 || isNaN(timeOfDay) || !merchantCategory || !transactionType) {
        alert("Please fill in all transaction attributes.");
        return;
    }

    // Activate Scanner Overlay Loader
    const scanner = document.getElementById("scanner-line");
    if (scanner) scanner.classList.remove("d-none");

    const payload = {
        card_number: cardNumber,
        amount: amount,
        time_of_day: timeOfDay,
        merchant_category: merchantCategory,
        transaction_type: transactionType
    };
    
    if (customerRiskScore !== "") {
        payload.customer_risk_score = customerRiskScore;
    }

    // Simulate scan wait time for premium feel (1200ms)
    setTimeout(() => {
        fetch("/api/predict", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        })
        .then(response => {
            if (!response.ok) {
                return response.json().then(err => { throw new Error(err.error || "Server error"); });
            }
            return response.json();
        })
        .then(result => {
            // Disable scanner line
            if (scanner) scanner.classList.add("d-none");

            // Cache prediction
            lastPrediction = {
                id: result.id,
                timestamp: result.timestamp,
                card_number: result.card_number,
                amount: amount,
                time_of_day: timeOfDay,
                merchant_category: merchantCategory,
                transaction_type: transactionType,
                customer_risk_score: result.customer_risk_score,
                prediction: result.prediction,
                probability: result.probability
            };

            // Populate Result Page Values
            document.getElementById("r-card").textContent = result.card_number;
            document.getElementById("r-amount").textContent = `$${amount.toFixed(2)}`;
            document.getElementById("r-time").textContent = `${timeOfDay}:00`;
            document.getElementById("r-merchant").textContent = merchantCategory;
            document.getElementById("r-type").textContent = transactionType;
            document.getElementById("result-risk-percent").textContent = `Fraud Risk: ${result.probability}%`;
            
            const riskBar = document.getElementById("result-risk-bar");
            riskBar.style.width = `${result.probability}%`;

            const resultCardBox = document.getElementById("result-card-box");
            const resultIcon = document.getElementById("result-icon");
            const resultStatusText = document.getElementById("result-status-text");
            const resultDescText = document.getElementById("result-desc-text");

            if (result.prediction === 1) {
                // Fraud Case (Red)
                resultCardBox.className = "p-4 rounded border mb-4 text-center res-fraud pulse-glowing-red";
                resultIcon.className = "fa-solid fa-circle-exclamation fs-1 mb-2 text-red";
                resultStatusText.textContent = "FRAUDULENT TRANSACTION";
                resultStatusText.className = "font-outfit fw-bold mb-1 text-red";
                resultDescText.textContent = "High anomalous behavior flagged by XGBoost model.";
                riskBar.className = "progress-bar bg-danger";

                // Show Premium Alert Popup Modal
                triggerFraudAlertModal(lastPrediction);
            } else {
                // Genuine Case (Green)
                resultCardBox.className = "p-4 rounded border mb-4 text-center res-genuine";
                resultIcon.className = "fa-solid fa-circle-check fs-1 mb-2 text-green";
                resultStatusText.textContent = "GENUINE TRANSACTION";
                resultStatusText.className = "font-outfit fw-bold mb-1 text-green";
                resultDescText.textContent = "Cleared. Transaction structures meet security metrics.";
                riskBar.className = "progress-bar bg-success";
            }

            // Switch to Result View Page
            switchSection("result-view");
            fetchHistory(true);
        })
        .catch(error => {
            if (scanner) scanner.classList.add("d-none");
            alert(`Prediction Error: ${error.message}`);
        });
    }, 1200);
}

// Show Fraud Modal
function triggerFraudAlertModal(predData) {
    const modalEl = document.getElementById("fraudAlertModal");
    if (!modalEl) return;

    document.getElementById("modal-fraud-desc").innerHTML = "Transaction blocked on card <b>" + predData.card_number + "</b>. Threat probability is extremely high.";
    document.getElementById("m-amount").textContent = `$${predData.amount.toFixed(2)}`;
    document.getElementById("m-time").textContent = `${predData.time_of_day}:00`;
    document.getElementById("m-merchant").textContent = predData.merchant_category;
    document.getElementById("m-risk").textContent = `${predData.probability}%`;

    const myModal = new bootstrap.Modal(modalEl);
    myModal.show();
}

// Single PDF Export Trigger
function exportSinglePDF(predictionData) {
    fetch("/api/history/export/pdf", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(predictionData)
    })
    .then(response => {
        if (!response.ok) throw new Error("Could not generate report PDF");
        return response.blob();
    })
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `Transaction_Report_TX-${predictionData.id}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
    })
    .catch(err => {
        alert(err.message);
    });
}

// Fetch Metrics and Draw Visual Charts
function fetchMetricsAndRenderCharts() {
    fetch("/api/metrics")
    .then(res => {
        if (!res.ok) throw new Error("Could not fetch ML metrics");
        return res.json();
    })
    .then(data => {
        // Update stats numbers on dashboard page
        document.getElementById("dash-total").textContent = data.data_stats.total_records.toLocaleString();
        document.getElementById("dash-fraud").textContent = data.data_stats.fraud_records.toLocaleString();
        document.getElementById("dash-genuine").textContent = data.data_stats.genuine_records.toLocaleString();
        document.getElementById("dash-accuracy").textContent = `${(data.accuracy * 100).toFixed(1)}%`;

        // Update home stats if already counted
        document.getElementById("stat-total").textContent = data.data_stats.total_records.toLocaleString();
        document.getElementById("stat-fraud").textContent = data.data_stats.fraud_records.toLocaleString();
        document.getElementById("stat-genuine").textContent = data.data_stats.genuine_records.toLocaleString();
        document.getElementById("stat-accuracy").textContent = `${(data.accuracy * 100).toFixed(1)}%`;

        // Render Charts
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "#E2E8F0" : "#334155";
        const textColor = isLight ? "#64748B" : "#94A3B8";

        renderRatioChart(data.data_stats.genuine_records, data.data_stats.fraud_records, textColor);
        renderMonthlyFraudChart(gridColor, textColor);
        renderTrendChart(gridColor, textColor);
    })
    .catch(err => {
        console.error("Dashboard metric loading error:", err);
    });
}

// Chart 1: Ratio Distribution Pie
function renderRatioChart(genuine, fraud, textColor) {
    const ctx = document.getElementById("ratioChart");
    if (!ctx) return;

    if (charts.ratio) charts.ratio.destroy();

    charts.ratio = new Chart(ctx, {
        type: 'pie',
        data: {
            labels: ['Genuine', 'Fraudulent'],
            datasets: [{
                data: [genuine, fraud],
                backgroundColor: ['#10B981', '#EF4444'],
                borderColor: '#1E293B',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { color: textColor, font: { family: 'Inter' } }
                }
            }
        }
    });
}

// Chart 2: Monthly Frauds (Bar Chart)
function renderMonthlyFraudChart(gridColor, textColor) {
    const ctx = document.getElementById("monthlyFraudChart");
    if (!ctx) return;

    if (charts.monthly) charts.monthly.destroy();

    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'];
    const monthlyData = [34, 45, 28, 56, 42, 51]; // Simulated values

    charts.monthly = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: months,
            datasets: [{
                label: 'Fraud Count',
                data: monthlyData,
                backgroundColor: '#2563EB',
                borderRadius: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { grid: { color: gridColor }, ticks: { color: textColor } },
                y: { grid: { color: gridColor }, ticks: { color: textColor } }
            },
            plugins: {
                legend: { display: false }
            }
        }
    });
}

// Chart 3: Fraud Trend (Line Chart)
function renderTrendChart(gridColor, textColor) {
    const ctx = document.getElementById("trendChart");
    if (!ctx) return;

    if (charts.trend) charts.trend.destroy();

    const dates = ['Wk 1', 'Wk 2', 'Wk 3', 'Wk 4', 'Wk 5', 'Wk 6', 'Wk 7', 'Wk 8'];
    const trendValues = [2.4, 2.8, 3.1, 1.8, 2.5, 4.2, 3.5, 2.1]; // Fraud rate percentage trend

    charts.trend = new Chart(ctx, {
        type: 'line',
        data: {
            labels: dates,
            datasets: [{
                label: 'Fraud Rate %',
                data: trendValues,
                borderColor: '#EF4444',
                backgroundColor: 'rgba(239, 68, 68, 0.1)',
                fill: true,
                tension: 0.3,
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { grid: { color: gridColor }, ticks: { color: textColor } },
                y: { 
                    grid: { color: gridColor }, 
                    ticks: { 
                        color: textColor,
                        callback: function(value) { return value + '%'; }
                    } 
                }
            },
            plugins: {
                legend: { labels: { color: textColor } }
            }
        }
    });
}

// Toggle Power BI embed container placeholder
function togglePBIMock() {
    const mock = document.getElementById("pbi-mock");
    const btn = document.getElementById("btn-toggle-pbi");
    if (mock.classList.contains("d-none")) {
        mock.classList.remove("d-none");
        btn.textContent = "Unload Power BI Dashboard";
    } else {
        mock.classList.add("d-none");
        btn.textContent = "Load Simulated Embedded Dashboard";
    }
}

// Simulated Admin Authentication Gate
function simulateAdminLogin() {
    isAdminUnlocked = true;
    document.getElementById("admin-auth-gate").classList.add("d-none");
    document.getElementById("admin-secured-panel").classList.remove("d-none");
    fetchHistory(true);
}

function simulateAdminLogout() {
    isAdminUnlocked = false;
    document.getElementById("admin-secured-panel").classList.add("d-none");
    document.getElementById("admin-auth-gate").classList.remove("d-none");
}

// Admin Panel Drag and Drop File Upload
function setupDragDropArea() {
    const dropArea = document.getElementById("drag-drop-area");
    const fileInput = document.getElementById("dataset-file");
    const statusDiv = document.getElementById("upload-status");

    if (!dropArea || !fileInput) return;

    // Click trigger file browser
    dropArea.addEventListener("click", () => fileInput.click());

    // Highlight drop area
    ['dragenter', 'dragover'].forEach(eventName => {
        dropArea.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropArea.classList.add("border-primary-blue");
        }, false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropArea.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropArea.classList.remove("border-primary-blue");
        }, false);
    });

    dropArea.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files.length) {
            handleFileUpload(files[0]);
        }
    });

    fileInput.addEventListener('change', function () {
        if (this.files.length) {
            handleFileUpload(this.files[0]);
        }
    });

    function handleFileUpload(file) {
        if (!file.name.endsWith('.csv')) {
            showStatus("Error: Only CSV files are supported.", "alert-danger");
            return;
        }

        const formData = new FormData();
        formData.append("file", file);

        showStatus("Uploading and validating file schema...", "alert-info");

        fetch("/api/upload", {
            method: "POST",
            body: formData
        })
        .then(res => {
            if (!res.ok) {
                return res.json().then(e => { throw new Error(e.error || "Upload failed"); });
            }
            return res.json();
        })
        .then(data => {
            showStatus(`Success! Dataset loaded. Records count: ${data.records.toLocaleString()}`, "alert-success");
        })
        .catch(err => {
            showStatus(`Upload Failed: ${err.message}`, "alert-danger");
        });
    }

    function showStatus(msg, alertClass) {
        statusDiv.className = `alert ${alertClass} small mt-3`;
        statusDiv.textContent = msg;
        statusDiv.classList.remove("d-none");
    }
}

// Trigger XGBoost Model Retraining
function triggerRetrain() {
    const consoleLogs = document.getElementById("retrain-console");
    const btn = document.getElementById("btn-retrain");

    if (!consoleLogs || !btn) return;

    btn.disabled = true;
    consoleLogs.classList.remove("d-none");
    consoleLogs.innerHTML = `<p class="mb-1 text-primary-blue">> Retrain sequence initiated...</p>`;

    // Add simulated logs steps
    const steps = [
        "> Loading transactions.csv...",
        "> Preprocessing: scaling numerical columns & hot-encoding categorical matrices...",
        "> Constructing train/test 80:20 partition splits...",
        "> Correcting class imbalances: scale_pos_weight optimized...",
        "> Fitting XGBoost boosting trees (100 estimators)...",
        "> Performing evaluation metrics scoring...",
        "> Saving model bin state and exporting configurations..."
    ];

    let logStep = 0;
    const interval = setInterval(() => {
        if (logStep < steps.length) {
            const p = document.createElement("p");
            p.className = "mb-1 text-muted";
            p.textContent = steps[logStep];
            consoleLogs.appendChild(p);
            consoleLogs.scrollTop = consoleLogs.scrollHeight;
            logStep++;
        } else {
            clearInterval(interval);
            // Execute actual retrain POST request to server
            executeServerRetrain();
        }
    }, 400);

    function executeServerRetrain() {
        fetch("/api/retrain", {
            method: "POST"
        })
        .then(res => {
            if (!res.ok) {
                return res.json().then(e => { throw new Error(e.error || "Retrain request failed"); });
            }
            return res.json();
        })
        .then(data => {
            const p = document.createElement("p");
            p.className = "mb-1 text-green fw-bold";
            p.textContent = `> SUCCESS: Retraining complete. New accuracy: ${(data.metrics.accuracy * 100).toFixed(2)}%`;
            consoleLogs.appendChild(p);
            consoleLogs.scrollTop = consoleLogs.scrollHeight;

            // Refresh dashboards and statistics
            fetchMetricsAndRenderCharts();
            btn.disabled = false;
        })
        .catch(err => {
            const p = document.createElement("p");
            p.className = "mb-1 text-red fw-bold";
            p.textContent = `> ERROR: Retrain failed: ${err.message}`;
            consoleLogs.appendChild(p);
            consoleLogs.scrollTop = consoleLogs.scrollHeight;
            btn.disabled = false;
        });
    }
}

// Fetch prediction history database log
function fetchHistory(resetPage = false) {
    if (resetPage) historyPage = 0;

    const search = document.getElementById("history-search")?.value || "";
    const classFilter = document.getElementById("history-filter-class")?.value || "";

    const offset = historyPage * historyLimit;

    fetch(`/api/history?search=${encodeURIComponent(search)}&class=${classFilter}&limit=${historyLimit}&offset=${offset}`)
    .then(res => {
        if (!res.ok) throw new Error("History loading failed");
        return res.json();
    })
    .then(data => {
        renderHistoryTable(data.records);
        updatePagination(data.total);
    })
    .catch(err => {
        console.error("History fetch error:", err);
    });
}

// Render history records in table
function renderHistoryTable(records) {
    const tbody = document.getElementById("history-table-body");
    if (!tbody) return;

    if (!records || records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="10" class="text-center py-4 text-theme-muted">No transaction logs match filters.</td></tr>`;
        return;
    }

    tbody.innerHTML = "";
    records.forEach(r => {
        const tr = document.createElement("tr");

        const statusClass = r.prediction === 1 ? "bg-danger-soft text-red" : "bg-success-soft text-green";
        const statusLabel = r.prediction === 1 ? "Fraudulent" : "Genuine";

        tr.innerHTML = `
            <td>#${r.id}</td>
            <td class="small">${r.timestamp}</td>
            <td class="font-monospace small">${r.card_number}</td>
            <td>$${r.amount.toFixed(2)}</td>
            <td>${r.merchant_category}</td>
            <td>${r.transaction_type}</td>
            <td>${r.customer_risk_score}/100</td>
            <td><span class="badge ${statusClass}">${statusLabel}</span></td>
            <td>${r.probability}%</td>
            <td>
                <button class="btn btn-outline-theme btn-sm py-0 px-2" onclick="downloadRowPDF(${JSON.stringify(r).replace(/"/g, '&quot;')})">
                    <i class="fa-solid fa-download text-primary-blue small"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// Row PDF trigger helper
function downloadRowPDF(rowRecord) {
    exportSinglePDF(rowRecord);
}

// Update Pagination footer
function updatePagination(totalCount) {
    const info = document.getElementById("history-pagination-info");
    const btnPrev = document.getElementById("btn-prev-page");
    const btnNext = document.getElementById("btn-next-page");

    if (!info || !btnPrev || !btnNext) return;

    const startIdx = totalCount === 0 ? 0 : historyPage * historyLimit + 1;
    const endIdx = Math.min((historyPage + 1) * historyLimit, totalCount);

    info.textContent = `Showing ${startIdx} to ${endIdx} of ${totalCount} entries`;

    btnPrev.disabled = historyPage === 0;
    btnNext.disabled = endIdx >= totalCount;
}

// Change history page
function changePage(direction) {
    historyPage += direction;
    fetchHistory();
}

// Export predictions Excel
function exportHistoryExcel() {
    window.location.href = "/api/history/export/excel";
}

// Feedback Form submit mock
function handleFeedbackSubmit(event) {
    event.preventDefault();
    document.getElementById("feedback-form").reset();
    const successDiv = document.getElementById("feedback-success");
    successDiv.classList.remove("d-none");
    setTimeout(() => successDiv.classList.add("d-none"), 5000);
}

// Helper: Debouncer for search inputs
function debounce(func, wait) {
    let timeout;
    return function (...args) {
        clearTimeout(timeout);
        timeout = setTimeout(() => func.apply(this, args), wait);
    };
}
