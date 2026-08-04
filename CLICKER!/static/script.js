document.addEventListener('DOMContentLoaded', function() {
    const clickBtn = document.getElementById('click-btn');
    const moneySpan = document.getElementById('money');
    const totalClicksSpan = document.getElementById('total-clicks');
    const incomeSpan = document.getElementById('income');
    const clickPowerSpan = document.getElementById('click-power');
    const clickLevelSpan = document.getElementById('click-level');
    const clickPowerDisplay = document.getElementById('click-power-display');
    const clickCostSpan = document.getElementById('click-cost');
    const autoclickLevelSpan = document.getElementById('autoclick-level');
    const autoclickIncomeSpan = document.getElementById('autoclick-income');
    const autoclickCostSpan = document.getElementById('autoclick-cost');
    const buyClickBtn = document.getElementById('buy-click');
    const buyAutoclickBtn = document.getElementById('buy-autoclick');
    const resetBtn = document.getElementById('reset-btn');
    const skinButtons = document.querySelectorAll('.buy-skin-btn');
    const gameBody = document.getElementById('game-body');

    function updateUI(data) {
        if (data.money !== undefined) moneySpan.textContent = Math.floor(data.money);
        if (data.total_clicks !== undefined) totalClicksSpan.textContent = data.total_clicks;
        if (data.income !== undefined) incomeSpan.textContent = data.income;
        if (data.click_power !== undefined) {
            clickPowerSpan.textContent = data.click_power;
            clickPowerDisplay.textContent = data.click_power;
        }
        if (data.new_click_power !== undefined) {
            clickPowerSpan.textContent = data.new_click_power;
            clickPowerDisplay.textContent = data.new_click_power;
        }
        if (data.new_level !== undefined) {
            clickLevelSpan.textContent = data.new_level;
            autoclickLevelSpan.textContent = data.new_level;
        }
        if (data.new_income !== undefined) {
            incomeSpan.textContent = data.new_income;
            autoclickIncomeSpan.textContent = data.new_income;
        }
        if (data.next_cost !== undefined) {
            clickCostSpan.textContent = data.next_cost;
        }
        if (data.new_money !== undefined) {
            moneySpan.textContent = Math.floor(data.new_money);
        }
        if (data.skin_color !== undefined) {
            gameBody.style.backgroundColor = data.skin_color;
        }
        refreshCosts();
    }

    function refreshCosts() {
        const clickLevel = parseInt(clickLevelSpan.textContent);
        const autoclickLevel = parseInt(autoclickLevelSpan.textContent);
        const clickCost = Math.floor(10 * Math.pow(3, clickLevel));
        clickCostSpan.textContent = clickCost;
        const autoclickCost = Math.floor(100 * Math.pow(autoclickLevel + 1, 2));
        autoclickCostSpan.textContent = autoclickCost;
    }

    clickBtn.addEventListener('click', function() {
        fetch('/api/click', { method: 'POST' })
            .then(res => res.json())
            .then(data => {
                if (data.error) {
                    alert(data.error);
                } else {
                    updateUI(data);
                    const effect = document.getElementById('click-effect');
                    effect.textContent = '+💲' + data.click_power;
                    effect.style.opacity = 1;
                    setTimeout(() => effect.style.opacity = 0, 300);
                }
            });
    });

    buyClickBtn.addEventListener('click', function() {
        fetch('/api/buy_click', { method: 'POST' })
            .then(res => res.json())
            .then(data => {
                if (data.error) {
                    alert(data.error);
                } else {
                    updateUI(data);
                    clickLevelSpan.textContent = data.new_level;
                    refreshCosts();
                }
            });
    });

    buyAutoclickBtn.addEventListener('click', function() {
        fetch('/api/buy_autoclick', { method: 'POST' })
            .then(res => res.json())
            .then(data => {
                if (data.error) {
                    alert(data.error);
                } else {
                    updateUI(data);
                    autoclickLevelSpan.textContent = data.new_level;
                    autoclickIncomeSpan.textContent = data.new_income;
                    refreshCosts();
                }
            });
    });

    skinButtons.forEach(btn => {
        btn.addEventListener('click', function() {
            const skinId = parseInt(this.dataset.skinId);
            fetch('/api/buy_skin', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ skin_id: skinId })
            })
            .then(res => res.json())
            .then(data => {
                if (data.error) {
                    alert(data.error);
                } else {
                    updateUI(data);
                    location.reload(); // обновить для смены фона
                }
            });
        });
    });

    resetBtn.addEventListener('click', function() {
        if (confirm('Вы уверены? Весь прогресс будет сброшен!')) {
            fetch('/api/reset', { method: 'POST' })
                .then(res => res.json())
                .then(data => {
                    if (data.status === 'ok') {
                        location.reload();
                    }
                });
        }
    });

    // Секретный чит: C H E A T
    let cheatSequence = [];
    const cheatCode = ['c', 'h', 'e', 'a', 't'];
    document.addEventListener('keydown', function(e) {
        cheatSequence.push(e.key.toLowerCase());
        if (cheatSequence.length > cheatCode.length) cheatSequence.shift();
        if (cheatSequence.join('') === cheatCode.join('')) {
            alert('💲 +1 триллион!');
            fetch('/api/cheat', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({amount: 1_000_000_000_000})
            })
            .then(r => r.json())
            .then(d => {
                if (d.error) alert('❌ ' + d.error);
                else location.reload();
            });
            cheatSequence = [];
        }
    });

    // Автотик
    setInterval(function() {
        fetch('/api/tick')
            .then(res => res.json())
            .then(data => {
                if (data.error) {
                    if (data.error === 'unauthorized') {
                        window.location.href = '/login';
                    }
                } else {
                    updateUI(data);
                    if (data.reached_quadrillion) {
                        alert('🎉 Вы достигли 10 квадриллионов! Вы на доске почёта!');
                        location.reload();
                    }
                }
            });
    }, 1000);

    refreshCosts();
});