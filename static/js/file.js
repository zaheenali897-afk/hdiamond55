let tl = gsap.timeline();
tl.from(".hero-image  ", {
    x: -30,
    opacity: 0,
    duration: 0.5,
});
tl.from(".hero-content  ", {
    x: 30,
    opacity: 0,
    duration: 0.5,
});

tl.from(".ring-grid .ring  ", {
    y: -50,
    opacity: 0,
    stagger: 0.1,
    duration:1,
    scrollTrigger:{
        trigger: ".ring-grid .ring ",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
   
});
tl.from(".ring-grid .ring  ", {
    y: -50,
    opacity: 0,
    stagger: 0.1,
    duration:1,
    scrollTrigger:{
        trigger: ".ring-grid .ring ",
        scroller: "body",
        start: "top 25%",
        end: "top 20%",
        scrub: 2,

    }
   
});
tl.from(" .box1",{
    x: -50,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
    scrollTrigger:{
        trigger: ".box1 ",
        scroller: "body",
        start: "top 5%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(" .box2",{
    y: 50,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
     scrollTrigger:{
        trigger: ".box2 ",
        scroller: "body",
        start: "top 5%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".box3",{
    x: 50,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
     scrollTrigger:{
        trigger: ".box3 ",
        scroller: "body",
        start: "top 5%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".made-box2",{
    y: -100,
    opacity:0,
    duration:1,
    delay:0,
    stagger: 0.2,
     scrollTrigger:{
        trigger: ".made-box2",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(" .short-content",{
    x: -30,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
     scrollTrigger:{
        trigger: " .short-content ",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".short-button",{
    x: 30,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
     scrollTrigger:{
        trigger: ".short-button",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".product",{
    y: -30,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
    scrollTrigger:{
        trigger: ".product",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".product-gallery",{
    x: 30,
    opacity:0,
    duration:1,
    delay:0.1,
    stagger: 0.2,
     scrollTrigger:{
        trigger: ".product-gallery",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})
tl.from(".product-content",{
    x: -30,
    opacity:0,
    duration:0.5,
    delay:0.1,
    // stagger: 0.2,
     scrollTrigger:{
        trigger: ".product-content ",
        scroller: "body",
        start: "top 20%",
        end: "top 20%",
        scrub: 2,

    }
})


