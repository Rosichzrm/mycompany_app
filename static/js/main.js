document.addEventListener('DOMContentLoaded', function() {
    // Подсветка активного пункта меню на основе URL
    const currentPath = window.location.pathname;
    document.querySelectorAll('.nav-link').forEach(link => {
        if (link.getAttribute('href') === currentPath) {
            link.classList.add('active');
        } else {
            link.classList.remove('active');
        }
    });

    // Пример анимации для кнопок при клике
    document.querySelectorAll('.btn').forEach(btn => {
        btn.addEventListener('click', function() {
            this.style.transform = 'scale(0.98)';
            setTimeout(() => this.style.transform = 'scale(1)', 100);
        });
    });
});
// Работа с модальным окном!!!!
document.body.addEventListener('htmx:afterSwap', function(evt) {
    if (evt.detail.target.id === "modals-here" || evt.detail.target.id === "modal-content") {
        const modalElement = document.getElementById('modals-here');
        
        // КРИТИЧЕСКИЙ ФИКС: Инициализируем и показываем, только если окно еще НЕ открыто
        let modal = bootstrap.Modal.getInstance(modalElement);
        if (!modal) {
            modal = new bootstrap.Modal(modalElement);
            modal.show();
        }
    }
});

// Мягкая очистка без затирания структуры DOM для будущих hx-target
document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        const modalContent = document.getElementById('modal-content');
        if (modalContent) { modalContent.innerHTML = ''; }
    }
});

// Закрытие по триггеру от сервера (HX-Trigger: closeModal)
document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) { modal.hide(); }
});