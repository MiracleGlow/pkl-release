        // 3. Chart JS Setup
        const ctx = document.getElementById('financeChart').getContext('2d');
        const getChartColors = (theme) => {
            const isDark = theme === 'dark';
            return {
                text: isDark ? '#9ca3af' : '#6b7280',
                grid: isDark ? '#374151' : '#f3f4f6',
                barBg: isDark ? '#374151' : '#e5e7eb'
            };
        };

        let colors = getChartColors(savedTheme);

        let myChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['M1', 'M2', 'M3', 'M4'],
                datasets: [{
                    label: 'Masuk',
                    data: [12, 19, 8, 15],
                    backgroundColor: '#4361ee',
                    borderRadius: 8,
                    barThickness: 12
                }, {
                    label: 'Keluar',
                    data: [8, 12, 15, 6],
                    backgroundColor: colors.barBg,
                    borderRadius: 8,
                    barThickness: 12
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: { display: true, color: colors.grid, drawBorder: false },
                        ticks: { display: false }
                    },
                    x: {
                        grid: { display: false },
                        ticks: { color: colors.text, font: { family: 'Poppins' } }
                    }
                },
                layout: { padding: 0 }
            }
        });

        function updateChart(theme) {
            const newColors = getChartColors(theme);
            myChart.options.scales.x.ticks.color = newColors.text;
            myChart.options.scales.y.grid.color = newColors.grid;
            myChart.data.datasets[1].backgroundColor = newColors.barBg;
            myChart.update();
        }