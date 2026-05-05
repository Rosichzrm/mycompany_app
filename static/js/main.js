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
// Ждем, пока HTMX загрузит контент в наш контейнер для модалок
document.body.addEventListener('htmx:afterSwap', function(evt) {
    if (evt.detail.target.id === "modals-here") {
        // Находим элемент модалки
        const modalElement = document.getElementById('modals-here');
        // Создаем экземпляр Bootstrap Modal
        const modal = new bootstrap.Modal(modalElement);
        // Показываем его
        modal.show();
    }
});

// Опционально: очистка содержимого после закрытия, чтобы при следующем открытии не мелькало старое
document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        document.getElementById('modals-here').innerHTML = '<div class="modal-dialog modal-dialog-centered" id="modal-content"></div>';
    }
});

// Слушаем событие 'closeModal', которое прилетает в заголовке от сервера
document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) {
        modal.hide();
    }
});